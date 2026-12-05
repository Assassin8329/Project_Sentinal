"""The monitored environment: services, ports and dependencies."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class ServiceSpec:
    name: str
    port: int
    depends_on: tuple[str, ...] = ()
    stable_version: str = "v1"
    capacity_rps: float = 60.0  # requests/second one instance can serve

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"


# "standard" (default) is three services and fits a small free host. "extended" is a five-service
# e-commerce-style graph (gateway -> api, auth; api -> db, cache; auth -> db) for a richer local demo.
PROFILE = os.environ.get("SENTORA_PROFILE", "standard").lower()

if PROFILE == "extended":
    SERVICES: dict[str, ServiceSpec] = {
        "db": ServiceSpec("db", 8101, capacity_rps=40.0),  # two request paths reach the database
        "cache": ServiceSpec("cache", 8104),
        "auth": ServiceSpec("auth", 8103, depends_on=("db",)),
        "api": ServiceSpec("api", 8102, depends_on=("db", "cache")),
        "gateway": ServiceSpec("gateway", 8100, depends_on=("api", "auth")),
    }
else:
    SERVICES = {
        "db": ServiceSpec("db", 8101, capacity_rps=20.0),
        "api": ServiceSpec("api", 8102, depends_on=("db",)),
        "gateway": ServiceSpec("gateway", 8100, depends_on=("api",)),
    }


def start_order() -> list[str]:
    """Dependencies first, so every service starts after what it relies on."""
    order: list[str] = []
    def visit(name: str) -> None:
        if name in order:
            return
        for dep in SERVICES[name].depends_on:
            visit(dep)
        order.append(name)
    for name in SERVICES:
        visit(name)
    return order


def request_paths(name: str) -> int:
    """How many call paths from the edge reach ``name`` (a probe on a caller also reaches it)."""
    return 1 + sum(request_paths(s.name) for s in SERVICES.values() if name in s.depends_on)


def dependents_of(name: str) -> list[str]:
    """Services that (transitively) depend on ``name`` - the blast radius."""
    found: list[str] = []
    frontier = [name]
    while frontier:
        current = frontier.pop()
        for svc in SERVICES.values():
            if current in svc.depends_on and svc.name not in found:
                found.append(svc.name)
                frontier.append(svc.name)
    return found


def dependencies_of(name: str) -> list[str]:
    """Services that ``name`` (transitively) relies on."""
    found: list[str] = []
    frontier = [name]
    while frontier:
        for dep in SERVICES[frontier.pop()].depends_on:
            if dep not in found:
                found.append(dep)
                frontier.append(dep)
    return found
