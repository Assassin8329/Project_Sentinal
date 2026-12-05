"""Allowlisted recovery actions and dedicated test service target.

Non-negotiable safety rules:
- LLM never runs shell commands. Only allowlisted action IDs.
- Each action has a fixed Python handler and strict parameter schema.
- Unknown action IDs are strictly rejected with UnknownActionError.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from pydantic import BaseModel, Field, ValidationError


class UnknownActionError(ValueError):
    """Raised when an action_id is not in the explicit recovery allowlist."""


class ActionParameterError(ValueError):
    """Raised when action parameters fail schema validation."""


class InspectLogsParams(BaseModel):
    tail_lines: int = Field(default=100, ge=1, le=2000)


class DrainConnectionsParams(BaseModel):
    grace_period_seconds: int = Field(default=15, ge=0, le=300)


class ClearCacheParams(BaseModel):
    namespace: str = Field(default="default", min_length=1, max_length=64)


class RestartServiceParams(BaseModel):
    graceful: bool = True
    timeout_seconds: int = Field(default=30, ge=5, le=300)


class ScaleContainerParams(BaseModel):
    replicas: int = Field(..., ge=1, le=20)


class RollbackDeployParams(BaseModel):
    target_revision: str = Field(default="previous", min_length=1, max_length=64)


@dataclass
class ServiceState:
    """In-memory state of a dedicated test service managed by recovery actions."""

    service: str
    healthy: bool = True
    replicas: int = 1
    revision: str = "v2"
    previous_revision: str = "v1"
    active_connections: int = 10
    cache_entries: int = 100
    restart_count: int = 0
    will_recover_on_restart: bool = True
    will_recover_on_drain: bool = True
    will_recover_on_scale: bool = True
    will_recover_on_rollback: bool = True
    logs: list[str] = field(default_factory=list)


class TargetServiceRegistry:
    """Simulated dedicated test application controller for safe recovery & testing."""

    def __init__(self) -> None:
        self._services: dict[str, ServiceState] = {}

    def register(self, state: ServiceState) -> ServiceState:
        self._services[state.service] = state
        return state

    def get(self, service: str) -> ServiceState:
        if service not in self._services:
            self._services[service] = ServiceState(service=service)
        return self._services[service]


@dataclass(frozen=True)
class AllowlistedActionSpec:
    """Definition of one allowlisted recovery action."""

    action_id: str
    description: str
    param_model: type[BaseModel]
    handler: Callable[[str, BaseModel, TargetServiceRegistry], dict[str, Any]]
    destructive: bool = False


def _handle_inspect_logs(
    service: str, params: BaseModel, targets: TargetServiceRegistry
) -> dict[str, Any]:
    assert isinstance(params, InspectLogsParams)
    state = targets.get(service)
    return {
        "action": "inspect_logs",
        "service": service,
        "lines_returned": len(state.logs[-params.tail_lines :]),
        "sample": state.logs[-params.tail_lines :],
    }


def _handle_drain_connections(
    service: str, params: BaseModel, targets: TargetServiceRegistry
) -> dict[str, Any]:
    assert isinstance(params, DrainConnectionsParams)
    state = targets.get(service)
    drained = state.active_connections
    state.active_connections = 0
    if state.will_recover_on_drain:
        state.healthy = True
    return {
        "action": "drain_connections",
        "service": service,
        "drained_connections": drained,
        "grace_period_seconds": params.grace_period_seconds,
    }


def _handle_clear_cache(
    service: str, params: BaseModel, targets: TargetServiceRegistry
) -> dict[str, Any]:
    assert isinstance(params, ClearCacheParams)
    state = targets.get(service)
    cleared = state.cache_entries
    state.cache_entries = 0
    return {
        "action": "clear_cache",
        "service": service,
        "namespace": params.namespace,
        "cleared_entries": cleared,
    }


def _handle_restart_service(
    service: str, params: BaseModel, targets: TargetServiceRegistry
) -> dict[str, Any]:
    assert isinstance(params, RestartServiceParams)
    state = targets.get(service)
    state.restart_count += 1
    if state.will_recover_on_restart:
        state.healthy = True
    return {
        "action": "restart_service",
        "service": service,
        "graceful": params.graceful,
        "restart_count": state.restart_count,
    }


def _handle_scale_container(
    service: str, params: BaseModel, targets: TargetServiceRegistry
) -> dict[str, Any]:
    assert isinstance(params, ScaleContainerParams)
    state = targets.get(service)
    prev = state.replicas
    state.replicas = params.replicas
    if state.will_recover_on_scale:
        state.healthy = True
    return {
        "action": "scale_container",
        "service": service,
        "previous_replicas": prev,
        "new_replicas": state.replicas,
    }


def _handle_rollback_deploy(
    service: str, params: BaseModel, targets: TargetServiceRegistry
) -> dict[str, Any]:
    assert isinstance(params, RollbackDeployParams)
    state = targets.get(service)
    prev = state.revision
    target_rev = (
        state.previous_revision
        if params.target_revision == "previous"
        else params.target_revision
    )
    state.revision = target_rev
    if state.will_recover_on_rollback:
        state.healthy = True
    return {
        "action": "rollback_deploy",
        "service": service,
        "from_revision": prev,
        "to_revision": target_rev,
    }


class ActionRegistry:
    """Strict allowlist registry for recovery actions."""

    def __init__(self, targets: Optional[TargetServiceRegistry] = None) -> None:
        self.targets = targets or TargetServiceRegistry()
        self._actions: dict[str, AllowlistedActionSpec] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        specs = [
            AllowlistedActionSpec(
                action_id="inspect_logs",
                description="Read bounded recent logs from the target service.",
                param_model=InspectLogsParams,
                handler=_handle_inspect_logs,
                destructive=False,
            ),
            AllowlistedActionSpec(
                action_id="drain_connections",
                description="Gracefully drain pooled connections on the target service.",
                param_model=DrainConnectionsParams,
                handler=_handle_drain_connections,
                destructive=False,
            ),
            AllowlistedActionSpec(
                action_id="clear_cache",
                description="Clear bounded application cache namespace.",
                param_model=ClearCacheParams,
                handler=_handle_clear_cache,
                destructive=False,
            ),
            AllowlistedActionSpec(
                action_id="restart_service",
                description="Restart the target test service container/process.",
                param_model=RestartServiceParams,
                handler=_handle_restart_service,
                destructive=True,
            ),
            AllowlistedActionSpec(
                action_id="scale_container",
                description="Scale service replicas within bounded min/max limits.",
                param_model=ScaleContainerParams,
                handler=_handle_scale_container,
                destructive=False,
            ),
            AllowlistedActionSpec(
                action_id="rollback_deploy",
                description="Roll back deployment to previous verified revision.",
                param_model=RollbackDeployParams,
                handler=_handle_rollback_deploy,
                destructive=True,
            ),
        ]
        for spec in specs:
            self._actions[spec.action_id] = spec

    def allowlist(self) -> tuple[str, ...]:
        """Return tuple of allowlisted action IDs."""
        return tuple(sorted(self._actions.keys()))

    def is_allowed(self, action_id: str) -> bool:
        return action_id in self._actions

    def get_spec(self, action_id: str) -> AllowlistedActionSpec:
        if action_id not in self._actions:
            raise UnknownActionError(
                f"Action '{action_id}' is not in the recovery allowlist: {self.allowlist()}"
            )
        return self._actions[action_id]

    def validate_params(self, action_id: str, params: dict[str, Any]) -> BaseModel:
        spec = self.get_spec(action_id)
        try:
            return spec.param_model(**(params or {}))
        except ValidationError as exc:
            raise ActionParameterError(
                f"Invalid parameters for '{action_id}': {exc}"
            ) from exc

    def execute(
        self,
        action_id: str,
        service: str,
        params: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        spec = self.get_spec(action_id)
        validated = self.validate_params(action_id, params or {})
        return spec.handler(service, validated, self.targets)
