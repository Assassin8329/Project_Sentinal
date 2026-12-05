"""Recovery policies: service permissions, risk levels, approval gates, and TTLs."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Optional

from ai_engine.schemas import RecoveryProposal, RiskLevel


class PolicyViolationError(PermissionError):
    """Raised when a recovery proposal or approval violates safety policy."""


class ApprovalExpiredError(TimeoutError):
    """Raised when an approval or execution attempt occurs after expiration."""


@dataclass(frozen=True)
class ActionPolicy:
    """Policy rule for an allowlisted action."""

    action_id: str
    risk_level: RiskLevel
    requires_approval: bool
    approval_ttl_seconds: int = 900
    allowed_environments: tuple[str, ...] = ("test", "staging")


DEFAULT_POLICIES: dict[str, ActionPolicy] = {
    "inspect_logs": ActionPolicy(
        action_id="inspect_logs",
        risk_level="low",
        requires_approval=False,
        approval_ttl_seconds=900,
    ),
    "clear_cache": ActionPolicy(
        action_id="clear_cache",
        risk_level="low",
        requires_approval=False,
        approval_ttl_seconds=900,
    ),
    "drain_connections": ActionPolicy(
        action_id="drain_connections",
        risk_level="medium",
        requires_approval=True,
        approval_ttl_seconds=900,
    ),
    "scale_container": ActionPolicy(
        action_id="scale_container",
        risk_level="medium",
        requires_approval=True,
        approval_ttl_seconds=900,
    ),
    "restart_service": ActionPolicy(
        action_id="restart_service",
        risk_level="high",
        requires_approval=True,
        approval_ttl_seconds=900,
    ),
    "rollback_deploy": ActionPolicy(
        action_id="rollback_deploy",
        risk_level="critical",
        requires_approval=True,
        approval_ttl_seconds=600,
    ),
}


class PolicyEngine:
    """Evaluates whether an action is permitted for a service and enforces approvals."""

    def __init__(
        self,
        policies: Optional[dict[str, ActionPolicy]] = None,
        service_allowlists: Optional[dict[str, set[str]]] = None,
        protected_services: Optional[set[str]] = None,
    ) -> None:
        self.policies = dict(policies or DEFAULT_POLICIES)
        self.service_allowlists = service_allowlists or {}
        self.protected_services = protected_services or set()

    def evaluate(
        self,
        service: str,
        action_id: str,
        environment: str = "test",
        diagnosis_confidence: float = 1.0,
    ) -> ActionPolicy:
        """Check service/environment policy and return effective ActionPolicy."""
        if action_id not in self.policies:
            raise PolicyViolationError(
                f"Action '{action_id}' has no approved recovery policy."
            )

        base_policy = self.policies[action_id]
        if environment not in base_policy.allowed_environments:
            raise PolicyViolationError(
                f"Environment '{environment}' is not permitted for automated recovery "
                f"(allowed: {base_policy.allowed_environments})."
            )

        if service in self.service_allowlists and action_id not in self.service_allowlists[service]:
            raise PolicyViolationError(
                f"Action '{action_id}' is not permitted for service '{service}'."
            )

        requires_approval = base_policy.requires_approval
        effective_risk = base_policy.risk_level

        # Low-confidence diagnoses or protected services always escalate to human approval
        if service in self.protected_services or (
            diagnosis_confidence < 0.6 and action_id != "inspect_logs"
        ):
            requires_approval = True
            if effective_risk == "low":
                effective_risk = "medium"

        return ActionPolicy(
            action_id=base_policy.action_id,
            risk_level=effective_risk,
            requires_approval=requires_approval,
            approval_ttl_seconds=base_policy.approval_ttl_seconds,
            allowed_environments=base_policy.allowed_environments,
        )

    def compute_expiry(
        self, policy: ActionPolicy, now: Optional[datetime] = None
    ) -> Optional[datetime]:
        """Compute approval expiration timestamp if approval is required."""
        if not policy.requires_approval:
            return None
        base_time = now or datetime.now(timezone.utc)
        return base_time + timedelta(seconds=policy.approval_ttl_seconds)

    @staticmethod
    def validate_approval(
        proposal: RecoveryProposal,
        approver: str,
        now: Optional[datetime] = None,
    ) -> None:
        """Enforce separation of duties and approval expiration."""
        current = now or datetime.now(timezone.utc)
        clean_approver = approver.strip()
        if not clean_approver:
            raise PolicyViolationError("Approver identity must be non-empty.")

        if clean_approver == proposal.requested_by:
            raise PolicyViolationError(
                f"Requester '{proposal.requested_by}' cannot approve their own recovery request."
            )

        if proposal.expires_at is not None and current > proposal.expires_at:
            raise ApprovalExpiredError(
                f"Recovery proposal '{proposal.proposal_id}' expired at {proposal.expires_at.isoformat()}."
            )

    @staticmethod
    def validate_execution_ready(
        proposal: RecoveryProposal,
        now: Optional[datetime] = None,
    ) -> None:
        """Verify proposal is approved (when required) and not expired before execution."""
        current = now or datetime.now(timezone.utc)
        if proposal.requires_approval:
            if proposal.status != "approved":
                raise PolicyViolationError(
                    f"Proposal '{proposal.proposal_id}' requires human approval (status={proposal.status})."
                )
            if proposal.expires_at is not None and current > proposal.expires_at:
                raise ApprovalExpiredError(
                    f"Approval for proposal '{proposal.proposal_id}' expired at {proposal.expires_at.isoformat()}."
                )
