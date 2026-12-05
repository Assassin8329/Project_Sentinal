"""Shared Pydantic schemas and interface contracts for Project Sentinel.

Covers:
- Subish -> Prem: AnomalyRecord, PredictionRecord, IncidentWindow
- Prem -> Backend/UI: Diagnosis, Hypothesis, RecoveryProposal, HealthCheckResult,
  RecoveryExecutionResult, AuditLogEntry
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal, Optional
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


def new_id(prefix: str) -> str:
    """Generate a compact unique identifier with a domain prefix."""
    return f"{prefix}_{uuid4().hex[:12]}"


SeverityLevel = Literal["low", "medium", "high", "critical"]
RiskLevel = Literal["low", "medium", "high", "critical"]
ProposalStatus = Literal[
    "pending_approval",
    "approved",
    "rejected",
    "expired",
    "executed",
    "failed",
    "escalated",
]
AuditEventType = Literal[
    "diagnosis_created",
    "proposal_created",
    "approval_granted",
    "approval_rejected",
    "approval_expired",
    "action_blocked",
    "action_executed",
    "verification_passed",
    "verification_failed",
    "incident_escalated",
    "learning_recorded",
]


class AnomalyRecord(BaseModel):
    """Anomaly emitted by Subish's ML detector."""

    service: str = Field(..., min_length=1)
    metric: str = Field(..., min_length=1)
    score: float = Field(..., ge=0.0, le=1.0)
    confidence: float = Field(..., ge=0.0, le=1.0)
    time_horizon: Optional[str] = None
    evidence: list[str] = Field(default_factory=list)
    observed_at: datetime = Field(default_factory=utc_now)


class PredictionRecord(BaseModel):
    """Predictive risk signal (must state risk + time horizon, never 'will fail')."""

    service: str = Field(..., min_length=1)
    metric: str = Field(..., min_length=1)
    risk_score: float = Field(..., ge=0.0, le=1.0)
    confidence: float = Field(..., ge=0.0, le=1.0)
    time_horizon: str = Field(..., min_length=1)
    summary: str = ""
    evidence: list[str] = Field(default_factory=list)
    observed_at: datetime = Field(default_factory=utc_now)

    @field_validator("summary")
    @classmethod
    def forbid_deterministic_failure_claim(cls, value: str) -> str:
        lowered = value.lower()
        if "will fail" in lowered or "guaranteed to fail" in lowered:
            raise ValueError(
                "Predictions must express risk and time horizon, never 'will fail'."
            )
        return value


class IncidentWindow(BaseModel):
    """Incident window passed to Prem's GenAI investigation pipeline."""

    incident_id: str = Field(default_factory=lambda: new_id("inc"))
    service: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    severity: SeverityLevel = "medium"
    environment: str = "test"
    metrics: dict[str, float | int | str] = Field(default_factory=dict)
    logs: list[str] = Field(default_factory=list)
    anomalies: list[AnomalyRecord] = Field(default_factory=list)
    predictions: list[PredictionRecord] = Field(default_factory=list)
    window_start: Optional[datetime] = None
    window_end: Optional[datetime] = None


class FiveWhysStep(BaseModel):
    """One step in a 5-Whys causal chain."""

    level: int = Field(..., ge=1, le=5)
    question: str = Field(..., min_length=1)
    answer: str = Field(..., min_length=1)
    evidence: list[str] = Field(default_factory=list)


class Hypothesis(BaseModel):
    """Evidence-backed root-cause hypothesis with explicit confidence."""

    cause: str = Field(..., min_length=1)
    confidence: float = Field(..., ge=0.0, le=1.0)
    evidence: list[str] = Field(default_factory=list)
    five_whys: list[FiveWhysStep] = Field(default_factory=list)


class Diagnosis(BaseModel):
    """Structured GenAI investigation result (Prem -> Backend)."""

    incident_id: str
    service: str
    summary: str = Field(..., min_length=1)
    hypotheses: list[Hypothesis] = Field(..., min_length=1)
    evidence: list[str] = Field(default_factory=list)
    confidence: float = Field(..., ge=0.0, le=1.0)
    uncertainty: str = Field(..., min_length=1)
    next_step: str = Field(..., min_length=1)
    suggested_action_id: Optional[str] = None
    suggested_params: dict[str, Any] = Field(default_factory=dict)
    rag_references: list[str] = Field(default_factory=list)
    provider_used: str = "unknown"
    model_used: str = "unknown"
    redaction_applied: bool = True
    injection_detected: bool = False
    injection_findings: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)


class RecoveryProposal(BaseModel):
    """Allowlisted recovery proposal awaiting policy/approval execution."""

    proposal_id: str = Field(default_factory=lambda: new_id("prop"))
    incident_id: str
    service: str
    action_id: str
    params: dict[str, Any] = Field(default_factory=dict)
    risk_level: RiskLevel
    requires_approval: bool
    rationale: str
    inspection_step: str
    diagnosis_confidence: float = Field(..., ge=0.0, le=1.0)
    requested_by: str = "sentinel_ai"
    status: ProposalStatus = "pending_approval"
    created_at: datetime = Field(default_factory=utc_now)
    expires_at: Optional[datetime] = None
    approved_by: Optional[str] = None
    approved_at: Optional[datetime] = None
    rejection_reason: Optional[str] = None
    shadow_test_passed: Optional[bool] = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class HealthCheckResult(BaseModel):
    """Pre-check or post-check service health verification result."""

    service: str
    phase: Literal["pre_check", "post_check", "shadow_check"]
    healthy: bool
    status_code: Optional[int] = None
    latency_ms: Optional[float] = None
    details: dict[str, Any] = Field(default_factory=dict)
    checked_at: datetime = Field(default_factory=utc_now)


class RecoveryExecutionResult(BaseModel):
    """Result of executing and verifying an approved recovery action."""

    proposal_id: str
    incident_id: str
    service: str
    action_id: str
    executed: bool
    verified: bool
    escalated: bool = False
    escalation_reason: Optional[str] = None
    pre_check: Optional[HealthCheckResult] = None
    post_check: Optional[HealthCheckResult] = None
    action_output: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime = Field(default_factory=utc_now)
    completed_at: datetime = Field(default_factory=utc_now)
    mttr_seconds: float = 0.0


class AuditLogEntry(BaseModel):
    """Append-only audit record for every diagnosis, approval, action, and escalation."""

    event_id: str = Field(default_factory=lambda: new_id("evt"))
    timestamp: datetime = Field(default_factory=utc_now)
    event_type: AuditEventType
    incident_id: str
    proposal_id: Optional[str] = None
    service: str
    actor: str
    action_id: Optional[str] = None
    risk_level: Optional[RiskLevel] = None
    details: dict[str, Any] = Field(default_factory=dict)
