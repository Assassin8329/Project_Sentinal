"""Runtime backends that own the lifecycle of monitored services.

``ProcessBackend`` runs each service as a local subprocess so the whole demo
works with no extra infrastructure. The interface is deliberately small so a
Docker or Kubernetes backend can be dropped in. Only services defined in the
topology can be controlled - there is no way to run arbitrary commands.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from collections import deque
from pathlib import Path
from typing import Protocol

import httpx

from sentora.topology import SERVICES, ServiceSpec, start_order

ROOT = Path(__file__).resolve().parents[2]


class Backend(Protocol):
    def start(self, name: str) -> None: ...
    def stop(self, name: str) -> None: ...
    def restart(self, name: str) -> None: ...
    def set_version(self, name: str, version: str) -> None: ...
    def version(self, name: str) -> str: ...
    def is_running(self, name: str) -> bool: ...
    def capacity(self, name: str) -> float: ...
    def set_capacity(self, name: str, rps: float) -> None: ...
    def logs(self, name: str, lines: int = 50) -> list[str]: ...


class ProcessBackend:
    def __init__(self, log_dir: Path | None = None) -> None:
        self.log_dir = log_dir or ROOT / ".runtime" / "logs"
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self._procs: dict[str, subprocess.Popen] = {}
        self._logs_started: set[str] = set()
        self._persistent: dict[str, str] = {}
        self._versions: dict[str, str] = {n: s.stable_version for n, s in SERVICES.items()}
        self._capacity: dict[str, float] = {n: s.capacity_rps for n, s in SERVICES.items()}

    def _spec(self, name: str) -> ServiceSpec:
        if name not in SERVICES:
            raise KeyError(f"unknown service: {name}")
        return SERVICES[name]

    def _log_path(self, name: str) -> Path:
        return self.log_dir / f"{name}.log"

    def start(self, name: str) -> None:
        spec = self._spec(name)
        if self.is_running(name):
            return
        deps = ",".join(f"{d}={SERVICES[d].url}" for d in spec.depends_on)
        env = {
            **os.environ,
            "SERVICE_NAME": name,
            "SERVICE_VERSION": self._versions[name],
            "DEPENDS_ON": deps,
            "PYTHONUNBUFFERED": "1",
            "PERSISTENT_FAULTS": self._persistent.get(name, ""),
            "CAPACITY_RPS": str(self._capacity[name]),
        }
        # First start in this run truncates stale logs from earlier runs; restarts keep appending.
        out = open(self._log_path(name), "ab" if name in self._logs_started else "wb")
        self._logs_started.add(name)
        self._procs[name] = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "sentora.demo.service:app",
             "--host", "127.0.0.1", "--port", str(spec.port), "--log-level", "warning"],
            cwd=ROOT, env=env, stdout=out, stderr=subprocess.STDOUT,
        )
        self._wait_live(spec)

    def _wait_live(self, spec: ServiceSpec, timeout: float = 20.0) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                if httpx.get(spec.url + "/health/live", timeout=1).status_code == 200:
                    return
            except httpx.HTTPError:
                time.sleep(0.2)
        raise TimeoutError(f"{spec.name} did not become live")

    def stop(self, name: str) -> None:
        proc = self._procs.pop(name, None)
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()

    def restart(self, name: str) -> None:
        self.stop(name)
        self.start(name)

    def set_persistent(self, name: str, spec: str) -> None:
        """Bake a misconfiguration into the deployment (demo scenarios only)."""
        self._spec(name)
        self._persistent[name] = spec

    def set_version(self, name: str, version: str) -> None:
        self._spec(name)
        self._versions[name] = version
        if version == SERVICES[name].stable_version:  # reverting to the known-good release reverts its config
            self._persistent.pop(name, None)

    def capacity(self, name: str) -> float:
        return self._capacity[self._spec(name).name]

    def set_capacity(self, name: str, rps: float) -> None:
        """Scale out (or in) without restarting: the running instance is told its new capacity."""
        self._spec(name)
        self._capacity[name] = float(rps)
        if self.is_running(name):
            httpx.post(SERVICES[name].url + "/capacity", json={"rps": float(rps)}, timeout=3).raise_for_status()

    def version(self, name: str) -> str:
        return self._versions[self._spec(name).name]

    def is_running(self, name: str) -> bool:
        proc = self._procs.get(name)
        return proc is not None and proc.poll() is None

    def logs(self, name: str, lines: int = 50) -> list[str]:
        path = self._log_path(self._spec(name).name)
        if not path.exists():
            return []
        with open(path, "r", errors="replace") as fh:
            return list(deque((ln.rstrip() for ln in fh), maxlen=lines))

    def start_all(self) -> None:
        for name in start_order():
            self.start(name)

    def stop_all(self) -> None:
        for name in list(self._procs):
            self.stop(name)
