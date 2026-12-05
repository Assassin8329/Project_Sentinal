"""Controlled failure scenarios for the demo environment (never touches anything else)."""

from __future__ import annotations

import httpx

from sentora.runtime.backend import Backend
from sentora.topology import SERVICES

import os

SURGE_RPS = float(os.environ.get("SENTORA_SURGE_RPS", "30"))

SCENARIOS = {
    "crash": "A service process dies.",
    "bad_config": "A bad configuration is deployed. Restarting does NOT fix it, so SENTORA must try another strategy.",
    "bad_deploy": "A faulty release is deployed and starts erroring.",
    "memory_leak": "A service leaks memory until it slows down.",
    "latency": "A service becomes slow with no obvious resource cause.",
    "cpu_spike": "A service becomes CPU saturated.",
    "traffic_surge": "Demand jumps well above capacity. A restart cannot help; SENTORA scales out.",
}


def inject(scenario: str, service: str, backend: Backend, load=None) -> str:
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario: {scenario}")
    if service not in SERVICES:
        raise ValueError(f"unknown service: {service}")
    url = SERVICES[service].url
    if scenario == "traffic_surge":
        if load is None:
            raise ValueError("traffic_surge needs the load generator")
        load.set_rps(SURGE_RPS)
        return f"Injected 'traffic_surge': demand raised to {SURGE_RPS:g} rps"
    if scenario == "bad_deploy":
        backend.set_version(service, "v2-bad")
        backend.restart(service)
    elif scenario == "bad_config":
        backend.set_persistent(service, "errors=0.7")
        backend.restart(service)
    elif scenario == "memory_leak":
        httpx.post(url + "/fault", json={"type": "memory_leak", "value": 4}, timeout=3)
    elif scenario == "latency":
        httpx.post(url + "/fault", json={"type": "latency", "value": 0.8}, timeout=3)
    elif scenario == "cpu_spike":
        httpx.post(url + "/fault", json={"type": "cpu_spike", "value": 1}, timeout=3)
    elif scenario == "crash":
        httpx.post(url + "/fault", json={"type": "crash", "value": 1}, timeout=3)
    return f"Injected '{scenario}' into {service}"
