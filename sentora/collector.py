"""Telemetry collection: probes each service and reads its metrics."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from collections import deque
from dataclasses import dataclass, asdict

import httpx
from prometheus_client.parser import text_string_to_metric_families

from sentora.topology import SERVICES

FEATURES = ("latency_ms", "error_rate", "memory_mb", "cpu_pct", "rps")


@dataclass
class Sample:
    service: str
    ts: float
    up: bool
    ready: bool
    latency_ms: float
    error_rate: float
    memory_mb: float
    cpu_pct: float
    rps: float = 0.0

    def vector(self) -> list[float]:
        return [getattr(self, f) for f in FEATURES]

    def to_dict(self) -> dict:
        return asdict(self)


def _parse(text: str) -> dict[str, float]:
    out: dict[str, float] = {"ok": 0.0, "err": 0.0}
    for fam in text_string_to_metric_families(text):
        for s in fam.samples:
            if s.name == "http_requests_total":
                key = "err" if s.labels.get("status", "200").startswith(("5",)) else "ok"
                out[key] += s.value
            elif s.name in ("process_memory_mb", "process_cpu_percent"):
                out[s.name] = s.value
    return out


class Collector:
    """Polls services and keeps a bounded history per service."""

    def __init__(self, history: int = 600) -> None:
        self.history: dict[str, deque[Sample]] = {n: deque(maxlen=history) for n in SERVICES}
        self._last_counts: dict[str, tuple[float, float, float]] = {}
        self._lock = threading.Lock()
        self._client = httpx.Client(timeout=2.0)
        self._pool = ThreadPoolExecutor(max_workers=len(SERVICES))

    def poll_service(self, name: str) -> Sample:
        spec = SERVICES[name]
        now = time.time()
        up = ready = False
        latency = 3000.0
        try:
            started = time.perf_counter()
            r = self._client.get(spec.url + "/work")
            latency = (time.perf_counter() - started) * 1000
            up = True
            ready = r.status_code == 200
            if not ready:
                ready = False
        except httpx.HTTPError:
            up = False
        mem = cpu = err_rate = rps = 0.0
        if not up:  # no point probing metrics on a dead service
            self._last_counts.pop(name, None)
            sample = Sample(name, now, False, False, latency, 0.0, 0.0, 0.0, 0.0)
            with self._lock:
                self.history[name].append(sample)
            return sample
        try:
            m = _parse(self._client.get(spec.url + "/metrics").text)
            mem = m.get("process_memory_mb", 0.0)
            cpu = m.get("process_cpu_percent", 0.0)
            prev_ok, prev_err, prev_t = self._last_counts.get(name, (m["ok"], m["err"], now))
            d_ok, d_err = m["ok"] - prev_ok, m["err"] - prev_err
            if d_ok < 0 or d_err < 0:  # process restarted, counters reset
                d_ok, d_err = m["ok"], m["err"]
            total = d_ok + d_err
            err_rate = d_err / total if total else 0.0
            elapsed = now - prev_t
            rps = total / elapsed if elapsed > 0.2 else 0.0
            self._last_counts[name] = (m["ok"], m["err"], now)
        except httpx.HTTPError:
            self._last_counts.pop(name, None)
        sample = Sample(name, now, up, ready, latency, err_rate, mem, cpu, rps)
        with self._lock:
            self.history[name].append(sample)
        return sample

    def poll_all(self) -> dict[str, Sample]:
        names = list(SERVICES)
        return dict(zip(names, self._pool.map(self.poll_service, names)))

    def recent(self, name: str, n: int = 30) -> list[Sample]:
        with self._lock:
            return list(self.history[name])[-n:]

    def latest(self, name: str) -> Sample | None:
        with self._lock:
            return self.history[name][-1] if self.history[name] else None


class LoadGenerator:
    """Sends steady traffic to the gateway. The rate can be raised to simulate a demand surge."""

    def __init__(self, url: str = "http://127.0.0.1:8100/work", rps: float = 5) -> None:
        self.url, self.rps = url, rps
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._epoch = 0
        self._lock = threading.Lock()

    def start(self) -> None:
        self._stop.clear()
        self.set_rps(self.rps)

    def set_rps(self, rps: float) -> None:
        """Change the request rate; old workers retire and a new set takes over."""
        with self._lock:
            self.rps = max(0.5, float(rps))
            self._epoch += 1
            workers = max(1, int(self.rps / 4 + 0.999))
            for _ in range(workers):
                t = threading.Thread(target=self._run, args=(self._epoch, workers), daemon=True)
                t.start()
                self._threads.append(t)

    def _run(self, epoch: int, workers: int) -> None:
        interval = workers / self.rps  # each worker sends rps/workers requests per second
        with httpx.Client(timeout=5.0) as client:
            while not self._stop.is_set() and epoch == self._epoch:
                started = time.time()
                try:
                    client.get(self.url)
                except httpx.HTTPError:
                    pass
                time.sleep(max(0.0, interval - (time.time() - started)))

    def stop(self) -> None:
        self._stop.set()
