"""Health verification before and after recovery execution (Week 8)."""

from __future__ import annotations

from typing import Callable, Optional

from ai_engine.schemas import HealthCheckResult
from recovery.actions import TargetServiceRegistry


class HealthVerifier:
    """Runs pre-check and post-check health probes on the target test service."""

    def __init__(
        self,
        targets: Optional[TargetServiceRegistry] = None,
        custom_probe: Optional[Callable[[str, str], HealthCheckResult]] = None,
    ) -> None:
        self.targets = targets or TargetServiceRegistry()
        self.custom_probe = custom_probe

    def check(self, service: str, phase: str) -> HealthCheckResult:
        """Run a pre_check, post_check, or shadow_check health probe."""
        if phase not in {"pre_check", "post_check", "shadow_check"}:
            raise ValueError(f"Invalid verification phase: {phase}")

        if self.custom_probe is not None:
            return self.custom_probe(service, phase)

        state = self.targets.get(service)
        return HealthCheckResult(
            service=service,
            phase=phase,  # type: ignore[arg-type]
            healthy=state.healthy,
            status_code=200 if state.healthy else 503,
            latency_ms=18.0 if state.healthy else 1200.0,
            details={
                "replicas": state.replicas,
                "revision": state.revision,
                "restart_count": state.restart_count,
                "active_connections": state.active_connections,
            },
        )
