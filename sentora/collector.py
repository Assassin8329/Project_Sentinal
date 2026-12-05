"""Telemetry collection: probes each service and reads its metrics."""

from __future__ import annotations

import math
import os
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from collections import deque
from dataclasses import dataclass, asdict

import httpx
from prometheus_client.parser import text_string_to_metric_families

from sentora.topology import SERVICES, dependents_of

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
            # The collector's own latency probe hits this service and every dependent's chain once per poll.
            probes = 1 + len(dependents_of(name))
            rps = max(0.0, total - probes) / elapsed if elapsed > 0.2 else 0.0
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
    """Sends traffic to the gateway with a realistic shape.

    The base rate is modulated by a slow "daily" wave (compressed to a few minutes), random jitter between
    requests, and occasional short bursts, so the baseline is noisy like production rather than flat.
    Set SENTORA_TRAFFIC=steady for a constant rate.
    """

    WAVE_PERIOD_S = float(os.environ.get("SENTORA_WAVE_PERIOD_S", "240"))
    WAVE_DEPTH = 0.25   # +/-25% around the base rate
    BURST_CHANCE = 0.02  # per second, once no burst is active

    def __init__(self, url: str = "http://127.0.0.1:8100/work", rps: float = 5) -> None:
        self.url, self.base = url, rps
        self.steady = os.environ.get("SENTORA_TRAFFIC", "").lower() == "steady"
        self.current = rps
        self._burst_until, self._burst_factor = 0.0, 1.0
        self._stop = threading.Event()
        self._epoch = 0
        self._lock = threading.Lock()
        self._t0 = time.time()

    @property
    def rps(self) -> float:
        return self.base

    def start(self) -> None:
        self._stop.clear()
        threading.Thread(target=self._modulate, daemon=True).start()
        self.set_rps(self.base)

    def _modulate(self) -> None:
        while not self._stop.is_set():
            now = time.time()
            if self.steady:
                self.current = self.base
            else:
                wave = 1 + self.WAVE_DEPTH * math.sin(2 * math.pi * (now - self._t0) / self.WAVE_PERIOD_S)
                if now > self._burst_until:
                    self._burst_factor = 1.0
                    if random.random() < self.BURST_CHANCE:
                        self._burst_factor = random.uniform(1.25, 1.6)
                        self._burst_until = now + random.uniform(4, 10)
                self.current = max(0.5, self.base * wave * self._burst_factor * random.uniform(0.95, 1.05))
            time.sleep(0.5)

    def set_rps(self, rps: float) -> None:
        """Change the base request rate; old workers retire and a new set takes over."""
        with self._lock:
            self.base = max(0.5, float(rps))
            self._epoch += 1
            workers = max(1, int(self.base * 1.8 / 4 + 0.999))
            for _ in range(workers):
                threading.Thread(target=self._run, args=(self._epoch, workers), daemon=True).start()

    def _run(self, epoch: int, workers: int) -> None:
        with httpx.Client(timeout=5.0) as client:
            while not self._stop.is_set() and epoch == self._epoch:
                started = time.time()
                try:
                    client.get(self.url)
                except httpx.HTTPError:
                    pass
                interval = workers / max(0.5, self.current) * random.uniform(0.6, 1.4)  # irregular gaps
                time.sleep(max(0.0, interval - (time.time() - started)))

    def stop(self) -> None:
        self._stop.set()
