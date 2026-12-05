"""Recovery Decision Engine (Week 8).

Implements the required flow from prem.md:
Incident -> AI recommends -> Policy check -> Approval needed?
  Yes: wait for approval (expires) -> execute
  No: execute
Execute -> Health verification -> success: record | failure: escalate
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from ai_engine.schemas import (
    Diagnosis,
    RecoveryExecutionResult,
    RecoveryProposal,
)
from knowledge_base.rag_store import KnowledgeBase
from recovery.actions import ActionRegistry, UnknownActionError
from recovery.audit import AuditLogger
from recovery.policies import ApprovalExpiredError, PolicyEngine, PolicyViolationError
from recovery.verification import HealthVerifier


class RecoveryDecisionEngine:
    """Coordinates allowlisted proposals, approvals, execution, verification, and escalation."""

    def __init__(
        self,
        action_registry: Optional[ActionRegistry] = None,
        policy_engine: Optional[PolicyEngine] = None,
        verifier: Optional[HealthVerifier] = None,
        audit_logger: Optional[AuditLogger] = None,
        knowledge_base: Optional[KnowledgeBase] = None,
    ) -> None:
        self.action_registry = action_registry or ActionRegistry()
        self.policy_engine = policy_engine or PolicyEngine()
        self.verifier = verifier or HealthVerifier(targets=self.action_registry.targets)
        self.audit_logger = audit_logger or AuditLogger()
        self.knowledge_base = knowledge_base
        self._proposals: dict[str, RecoveryProposal] = {}
        self._executions: list[RecoveryExecutionResult] = []
        self._diagnoses: dict[str, Diagnosis] = {}

    def get_proposal(self, proposal_id: str) -> RecoveryProposal:
        if proposal_id not in self._proposals:
            raise KeyError(f"Unknown proposal_id: {proposal_id}")
        return self._proposals[proposal_id]

    def propose(
        self,
        diagnosis: Diagnosis,
        requested_by: str = "sentinel_ai",
        environment: str = "test",
        params_override: Optional[dict[str, Any]] = None,
        now: Optional[datetime] = None,
    ) -> RecoveryProposal:
        """Map a Diagnosis to a validated, allowlisted RecoveryProposal."""
        self._diagnoses[diagnosis.incident_id] = diagnosis
        action_id = (diagnosis.suggested_action_id or "").strip()

        if not action_id or not self.action_registry.is_allowed(action_id):
            self.audit_logger.record(
                event_type="action_blocked",
                incident_id=diagnosis.incident_id,
                service=diagnosis.service,
                actor=requested_by,
                action_id=action_id or None,
                details={
                    "reason": "unknown_or_disallowed_action",
                    "allowlist": list(self.action_registry.allowlist()),
                },
            )
            raise UnknownActionError(
                f"LLM suggested disallowed or unknown action '{action_id}'. "
                f"Allowed: {self.action_registry.allowlist()}"
            )

        params = dict(
            params_override if params_override is not None else diagnosis.suggested_params
        )
        self.action_registry.validate_params(action_id, params)

        policy = self.policy_engine.evaluate(
            service=diagnosis.service,
            action_id=action_id,
            environment=environment,
            diagnosis_confidence=diagnosis.confidence,
        )
        created_at = now or datetime.now(timezone.utc)
        expires_at = self.policy_engine.compute_expiry(policy, now=created_at)

        proposal = RecoveryProposal(
            incident_id=diagnosis.incident_id,
            service=diagnosis.service,
            action_id=action_id,
            params=params,
            risk_level=policy.risk_level,
            requires_approval=policy.requires_approval,
            rationale=diagnosis.summary,
            inspection_step=diagnosis.next_step,
            diagnosis_confidence=diagnosis.confidence,
            requested_by=requested_by,
            status="pending_approval" if policy.requires_approval else "approved",
            created_at=created_at,
            expires_at=expires_at,
        )
        self._proposals[proposal.proposal_id] = proposal

        self.audit_logger.record(
            event_type="proposal_created",
            incident_id=proposal.incident_id,
            proposal_id=proposal.proposal_id,
            service=proposal.service,
            actor=requested_by,
            action_id=proposal.action_id,
            risk_level=proposal.risk_level,
            details={
                "requires_approval": proposal.requires_approval,
                "params": proposal.params,
                "expires_at": proposal.expires_at.isoformat()
                if proposal.expires_at
                else None,
            },
        )
        return proposal

    def approve(
        self,
        proposal_id: str,
        approver: str,
        now: Optional[datetime] = None,
    ) -> RecoveryProposal:
        """Approve a pending recovery proposal after enforcing separation of duties and TTL."""
        proposal = self.get_proposal(proposal_id)
        current = now or datetime.now(timezone.utc)

        if proposal.status in {"rejected", "executed", "escalated", "expired"}:
            raise PolicyViolationError(
                f"Cannot approve proposal '{proposal_id}' in status '{proposal.status}'."
            )

        try:
            self.policy_engine.validate_approval(proposal, approver=approver, now=current)
        except ApprovalExpiredError:
            updated = proposal.model_copy(update={"status": "expired"})
            self._proposals[proposal_id] = updated
            self.audit_logger.record(
                event_type="approval_expired",
                incident_id=updated.incident_id,
                proposal_id=updated.proposal_id,
                service=updated.service,
                actor=approver,
                action_id=updated.action_id,
                risk_level=updated.risk_level,
                details={"expired_at": updated.expires_at.isoformat() if updated.expires_at else None},
            )
            raise
        except PolicyViolationError as exc:
            self.audit_logger.record(
                event_type="action_blocked",
                incident_id=proposal.incident_id,
                proposal_id=proposal.proposal_id,
                service=proposal.service,
                actor=approver,
                action_id=proposal.action_id,
                risk_level=proposal.risk_level,
                details={"reason": str(exc)},
            )
            raise

        updated = proposal.model_copy(
            update={
                "status": "approved",
                "approved_by": approver,
                "approved_at": current,
            }
        )
        self._proposals[proposal_id] = updated
        self.audit_logger.record(
            event_type="approval_granted",
            incident_id=updated.incident_id,
            proposal_id=updated.proposal_id,
            service=updated.service,
            actor=approver,
            action_id=updated.action_id,
            risk_level=updated.risk_level,
            details={"requested_by": updated.requested_by},
        )
        return updated

    def reject(
        self,
        proposal_id: str,
        rejector: str,
        reason: str = "Rejected by operator",
    ) -> RecoveryProposal:
        """Reject a recovery proposal and log the rejection."""
        proposal = self.get_proposal(proposal_id)
        updated = proposal.model_copy(
            update={"status": "rejected", "rejection_reason": reason}
        )
        self._proposals[proposal_id] = updated
        self.audit_logger.record(
            event_type="approval_rejected",
            incident_id=updated.incident_id,
            proposal_id=updated.proposal_id,
            service=updated.service,
            actor=rejector,
            action_id=updated.action_id,
            risk_level=updated.risk_level,
            details={"reason": reason},
        )
        return updated

    def execute(
        self,
        proposal_id: str,
        executor: str = "recovery_engine",
        now: Optional[datetime] = None,
    ) -> RecoveryExecutionResult:
        """Execute an approved allowlisted recovery action and verify health."""
        proposal = self.get_proposal(proposal_id)
        started_at = now or datetime.now(timezone.utc)

        try:
            self.policy_engine.validate_execution_ready(proposal, now=started_at)
        except ApprovalExpiredError:
            self._proposals[proposal_id] = proposal.model_copy(update={"status": "expired"})
            self.audit_logger.record(
                event_type="approval_expired",
                incident_id=proposal.incident_id,
                proposal_id=proposal.proposal_id,
                service=proposal.service,
                actor=executor,
                action_id=proposal.action_id,
                risk_level=proposal.risk_level,
            )
            raise
        except PolicyViolationError as exc:
            self.audit_logger.record(
                event_type="action_blocked",
                incident_id=proposal.incident_id,
                proposal_id=proposal.proposal_id,
                service=proposal.service,
                actor=executor,
                action_id=proposal.action_id,
                risk_level=proposal.risk_level,
                details={"reason": str(exc)},
            )
            raise

        pre_check = self.verifier.check(proposal.service, phase="pre_check")

        action_output: dict[str, Any] = {}
        action_error: Optional[str] = None
        executed = False
        try:
            action_output = self.action_registry.execute(
                action_id=proposal.action_id,
                service=proposal.service,
                params=proposal.params,
            )
            executed = True
            self.audit_logger.record(
                event_type="action_executed",
                incident_id=proposal.incident_id,
                proposal_id=proposal.proposal_id,
                service=proposal.service,
                actor=executor,
                action_id=proposal.action_id,
                risk_level=proposal.risk_level,
                details={"pre_check_healthy": pre_check.healthy, "output": action_output},
            )
        except Exception as exc:
            action_error = str(exc)

        post_check = self.verifier.check(proposal.service, phase="post_check")
        completed_at = datetime.now(timezone.utc)
        mttr_seconds = max(
            0.0,
            round((completed_at - proposal.created_at).total_seconds(), 4),
        )

        verified = executed and post_check.healthy and action_error is None
        escalated = not verified
        escalation_reason: Optional[str] = None

        if verified:
            self._proposals[proposal_id] = proposal.model_copy(update={"status": "executed"})
            self.audit_logger.record(
                event_type="verification_passed",
                incident_id=proposal.incident_id,
                proposal_id=proposal.proposal_id,
                service=proposal.service,
                actor=executor,
                action_id=proposal.action_id,
                risk_level=proposal.risk_level,
                details={"status_code": post_check.status_code, "mttr_seconds": mttr_seconds},
            )
            self._record_learning(proposal, outcome="success", notes="Post-check healthy")
        else:
            escalation_reason = (
                action_error
                or f"Post-recovery health check failed (status_code={post_check.status_code})."
            )
            self._proposals[proposal_id] = proposal.model_copy(update={"status": "escalated"})
            self.audit_logger.record(
                event_type="verification_failed",
                incident_id=proposal.incident_id,
                proposal_id=proposal.proposal_id,
                service=proposal.service,
                actor=executor,
                action_id=proposal.action_id,
                risk_level=proposal.risk_level,
                details={"reason": escalation_reason},
            )
            self.audit_logger.record(
                event_type="incident_escalated",
                incident_id=proposal.incident_id,
                proposal_id=proposal.proposal_id,
                service=proposal.service,
                actor=executor,
                action_id=proposal.action_id,
                risk_level=proposal.risk_level,
                details={"reason": escalation_reason, "no_blind_retry": True},
            )
            self._record_learning(
                proposal,
                outcome="failure",
                notes=escalation_reason,
                is_negative_example=True,
            )

        result = RecoveryExecutionResult(
            proposal_id=proposal.proposal_id,
            incident_id=proposal.incident_id,
            service=proposal.service,
            action_id=proposal.action_id,
            executed=executed,
            verified=verified,
            escalated=escalated,
            escalation_reason=escalation_reason,
            pre_check=pre_check,
            post_check=post_check,
            action_output=action_output,
            started_at=started_at,
            completed_at=completed_at,
            mttr_seconds=mttr_seconds,
        )
        self._executions.append(result)
        return result

    def _record_learning(
        self,
        proposal: RecoveryProposal,
        outcome: str,
        notes: str,
        is_negative_example: bool = False,
    ) -> None:
        if self.knowledge_base is None:
            return
        diag = self._diagnoses.get(proposal.incident_id)
        doc_id = self.knowledge_base.record_incident_outcome(
            incident_id=proposal.incident_id,
            service=proposal.service,
            symptoms=diag.summary if diag else proposal.rationale,
            diagnosis_summary=diag.summary if diag else proposal.rationale,
            action_id=proposal.action_id,
            outcome=outcome,
            notes=notes,
            is_negative_example=is_negative_example,
        )
        self.audit_logger.record(
            event_type="learning_recorded",
            incident_id=proposal.incident_id,
            proposal_id=proposal.proposal_id,
            service=proposal.service,
            actor="knowledge_base",
            action_id=proposal.action_id,
            risk_level=proposal.risk_level,
            details={"doc_id": doc_id, "outcome": outcome},
        )

    def compute_metrics(self) -> dict[str, float | int]:
        """Compute MTTR and recovery success rate across executed recoveries."""
        total = len(self._executions)
        if total == 0:
            return {
                "total_recoveries": 0,
                "successful_recoveries": 0,
                "escalated_recoveries": 0,
                "recovery_success_rate": 0.0,
                "avg_mttr_seconds": 0.0,
            }
        successes = sum(1 for r in self._executions if r.verified)
        escalated = sum(1 for r in self._executions if r.escalated)
        avg_mttr = round(sum(r.mttr_seconds for r in self._executions) / total, 4)
        return {
            "total_recoveries": total,
            "successful_recoveries": successes,
            "escalated_recoveries": escalated,
            "recovery_success_rate": round(successes / total, 4),
            "avg_mttr_seconds": avg_mttr,
        }
