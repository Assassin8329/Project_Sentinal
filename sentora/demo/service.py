"""A small configurable service used as the monitored target.

One app, many roles: the role, port, version and dependencies come from
environment variables. Faults can be injected over HTTP so recovery can be
demonstrated safely. A restart naturally clears in-process faults, and a
"bad" release version misbehaves until it is rolled back.
"""

from __future__ import annotations

import asyncio
import collections
import logging
import os
import random
import sys
import time

import httpx
import psutil
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, generate_latest
from fastapi.responses import Response

NAME = os.environ.get("SERVICE_NAME", "service")
VERSION = os.environ.get("SERVICE_VERSION", "v1")
BAD_VERSIONS = {"v2-bad"}
CAPACITY_RPS = float(os.environ.get("CAPACITY_RPS", "20"))  # requests/second this instance can serve
LEAK_CAP_ITEMS = int(os.environ.get("SENTORA_LEAK_CAP_ITEMS", "80"))  # x4 MB; lower it on small hosts
DEPENDENCIES = [d for d in os.environ.get("DEPENDS_ON", "").split(",") if d]  # name=url

logging.basicConfig(
    stream=sys.stdout,
    level=logging.INFO,
    format="%(asctime)s %(levelname)s " + NAME + " %(message)s",
)
log = logging.getLogger(NAME)

registry = CollectorRegistry()
REQS = Counter("http_requests_total", "HTTP requests", ("status",), registry=registry)
LAT = Histogram(
    "http_request_duration_seconds", "Request latency", registry=registry,
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)
MEM = Gauge("process_memory_mb", "Resident memory in MB", registry=registry)
CPU = Gauge("process_cpu_percent", "Process CPU percent", registry=registry)
CAP = Gauge("service_capacity_rps", "Configured capacity in requests per second", registry=registry)
CAP.set(CAPACITY_RPS)
INFO = Gauge("service_info", "Service version", ("version",), registry=registry)
INFO.labels(VERSION).set(1)

_proc = psutil.Process()
_leak: list[bytearray] = []
_recent: collections.deque = collections.deque()  # request timestamps, last second
_last_sat_log = 0.0
faults: dict[str, float] = {}

# A misconfiguration baked into the deployment: it is re-applied on every start, so a plain
# restart does not clear it. Only reverting the configuration (a rollback) does.
for _item in filter(None, os.environ.get("PERSISTENT_FAULTS", "").split(",")):
    _k, _, _v = _item.partition("=")
    faults[_k] = float(_v or 1)

app = FastAPI(title=f"demo-{NAME}")
_client: httpx.AsyncClient | None = None


class Fault(BaseModel):
    type: str  # latency | errors | memory_leak | cpu_spike | crash
    value: float = 0.0


def _effective_faults() -> dict[str, float]:
    active = dict(faults)
    if VERSION in BAD_VERSIONS:
        active.setdefault("errors", 0.6)
        active.setdefault("latency", 0.4)
    return active


async def _leak_task() -> None:
    while True:
        await asyncio.sleep(0.5)
        if "memory_leak" in faults:
            if len(_leak) < LEAK_CAP_ITEMS:  # hard cap keeps the demo safe on small hosts
                _leak.append(bytearray(int(faults["memory_leak"] * 1024 * 1024)))


@app.on_event("startup")
async def _startup() -> None:
    global _client
    _client = httpx.AsyncClient(timeout=3, verify=False)
    asyncio.create_task(_leak_task())
    _proc.cpu_percent(None)
    log.info("started version=%s deps=%s", VERSION, DEPENDENCIES or "none")
    if os.environ.get("PERSISTENT_FAULTS"):
        log.error("config reload: invalid override '%s' from deploy manifest is active; elevated error rate expected",
                  os.environ["PERSISTENT_FAULTS"])
    if VERSION in BAD_VERSIONS:
        log.error("release %s loaded with known regression: elevated error rate", VERSION)


@app.get("/health/live")
async def live() -> dict:
    return {"status": "ok", "service": NAME, "version": VERSION}


@app.get("/health/ready")
async def ready() -> dict:
    eff = _effective_faults()
    if eff.get("errors", 0) >= 0.5:
        raise HTTPException(503, "service degraded")
    return {"status": "ready"}


@app.get("/work")
async def work() -> dict:
    started = time.perf_counter()
    eff = _effective_faults()
    status = 200
    try:
        if "crash" in eff:
            log.critical("fatal: simulated crash, exiting")
            os._exit(1)
        if "cpu_spike" in eff:
            end = time.perf_counter() + 0.15
            while time.perf_counter() < end:
                pass
            log.warning("cpu saturation detected, request took the slow path")
        now_t = time.monotonic()
        _recent.append(now_t)
        while _recent and now_t - _recent[0] > 1.0:
            _recent.popleft()
        load = len(_recent)
        if load > CAPACITY_RPS:  # demand above capacity: requests queue up and latency grows
            global _last_sat_log
            if now_t - _last_sat_log > 2.0:
                _last_sat_log = now_t
                log.warning("request queue saturated: %d rps against capacity %d rps", load, CAPACITY_RPS)
            await asyncio.sleep(min(2.0, (load / CAPACITY_RPS - 1) * 0.25))
        mem = _proc.memory_info().rss / 1e6
        if "memory_leak" in eff and mem > 150:
            await asyncio.sleep(min(2.0, (mem - 150) / 150))
            log.warning("high memory pressure rss=%.0fMB, GC pauses increasing latency", mem)
        if "latency" in eff:
            await asyncio.sleep(eff["latency"])
        if random.random() < eff.get("errors", 0):
            status = 500
            log.error("unhandled error processing request (version=%s)", VERSION)
            raise HTTPException(500, "internal error")
        for dep in DEPENDENCIES:
            dep_name, url = dep.split("=", 1)
            try:
                r = await _client.get(url + "/work")
                r.raise_for_status()
            except Exception as exc:  # noqa: BLE001
                status = 502
                log.error("dependency %s failed: %s", dep_name, type(exc).__name__)
                raise HTTPException(502, f"dependency {dep_name} unavailable") from exc
        return {"service": NAME, "version": VERSION}
    finally:
        REQS.labels(str(status)).inc()
        LAT.observe(time.perf_counter() - started)


@app.get("/metrics")
async def metrics() -> Response:
    MEM.set(_proc.memory_info().rss / 1e6)
    CPU.set(_proc.cpu_percent(None))
    return Response(generate_latest(registry), media_type="text/plain; version=0.0.4")


@app.post("/fault")
async def inject(fault: Fault) -> dict:
    """Controlled fault injection for demos and tests."""
    if fault.type not in {"latency", "errors", "memory_leak", "cpu_spike", "crash"}:
        raise HTTPException(400, "unknown fault type")
    faults[fault.type] = fault.value
    log.debug("fault injected: %s=%s", fault.type, fault.value)
    return {"active": faults}


class Capacity(BaseModel):
    rps: float


@app.post("/capacity")
async def set_capacity(body: Capacity) -> dict:
    """Hot scale-out/in: change how many requests per second this instance can serve."""
    global CAPACITY_RPS
    if not 1 <= body.rps <= 1000:
        raise HTTPException(400, "capacity must be between 1 and 1000 rps")
    CAPACITY_RPS = body.rps
    CAP.set(CAPACITY_RPS)
    return {"capacity_rps": CAPACITY_RPS}


@app.delete("/fault")
async def clear() -> dict:
    faults.clear()
    _leak.clear()
    log.debug("faults cleared")
    return {"active": faults}
