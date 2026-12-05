"""The monitored environment: services, ports and dependencies."""

from __future__ import annotations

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


SERVICES: dict[str, ServiceSpec] = {
    "db": ServiceSpec("db", 8101, capacity_rps=20.0),
    "api": ServiceSpec("api", 8102, depends_on=("db",)),
    "gateway": ServiceSpec("gateway", 8100, depends_on=("api",)),
}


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
