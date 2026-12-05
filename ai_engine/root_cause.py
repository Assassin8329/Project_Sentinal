"""Root-cause hypothesis builder with uncertainty and inspection-first guarantees.

Enforces prem.md & master-plan.md rules:
- Produce hypotheses, each with evidence and confidence.
- 5-Whys structured reasoning when available.
- AI states uncertainty explicitly; never presents a guess as fact.
- Recommended next_step always includes an inspection step before any action.
"""

from __future__ import annotations

from typing import Any, Optional

from ai_engine.schemas import Diagnosis, FiveWhysStep, Hypothesis, IncidentWindow

_INSPECTION_KEYWORDS = (
    "inspect",
    "check",
    "verify",
    "review",
    "examine",
    "audit",
    "confirm",
    "query",
    "read",
)


def _clamp_confidence(value: Any, default: float = 0.5) -> float:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return default
    return round(max(0.0, min(1.0, numeric)), 4)


def ensure_inspection_first_next_step(next_step: str, service: str) -> str:
    """Guarantee that next_step always mandates an inspection step before action."""
    cleaned = (next_step or "").strip()
    if not cleaned:
        return (
            f"Inspect {service} logs, active metrics, and dependency health before "
            "proposing or executing any recovery action."
        )

    lowered = cleaned.lower()
    if any(keyword in lowered for keyword in _INSPECTION_KEYWORDS):
        return cleaned

    return f"Inspect {service} telemetry and logs first, then evaluate: {cleaned}"


def ensure_explicit_uncertainty(
    uncertainty: str,
    confidence: float,
    incident: IncidentWindow,
) -> str:
    """Ensure uncertainty is explicitly surfaced and never omitted."""
    cleaned = (uncertainty or "").strip()
    if cleaned:
        return cleaned

    missing_signals: list[str] = []
    if not incident.logs:
        missing_signals.append("application log lines")
    if not incident.metrics:
        missing_signals.append("resource/latency metrics")
    if not incident.predictions:
        missing_signals.append("predictive risk horizon")

    if missing_signals:
        return (
            "Partial telemetry only; missing "
            + ", ".join(missing_signals)
            + f". Overall confidence is {confidence:.2f}; treat hypotheses as provisional."
        )

    return (
        f"Diagnosis confidence is {confidence:.2f}; underlying root cause remains "
        "probabilistic until verified via direct inspection."
    )


def build_hypotheses(
    raw_hypotheses: Any,
    fallback_summary: str,
    fallback_evidence: list[str],
) -> list[Hypothesis]:
    """Parse, validate, and sort root-cause hypotheses by confidence descending."""
    parsed: list[Hypothesis] = []
    if isinstance(raw_hypotheses, list):
        for item in raw_hypotheses:
            if not isinstance(item, dict):
                continue
            cause = str(item.get("cause") or "").strip()
            if not cause:
                continue
            conf = _clamp_confidence(item.get("confidence"), default=0.5)
            evidence_raw = item.get("evidence") or []
            evidence = [str(ev).strip() for ev in evidence_raw if str(ev).strip()]
            if not evidence:
                evidence = ["Insufficient direct evidence in window; requires inspection."]

            five_whys: list[FiveWhysStep] = []
            raw_whys = item.get("five_whys") or []
            if isinstance(raw_whys, list):
                for idx, step in enumerate(raw_whys[:5], start=1):
                    if not isinstance(step, dict):
                        continue
                    q = str(step.get("question") or "").strip()
                    a = str(step.get("answer") or "").strip()
                    if q and a:
                        step_ev = [
                            str(e).strip()
                            for e in (step.get("evidence") or [])
                            if str(e).strip()
                        ]
                        five_whys.append(
                            FiveWhysStep(
                                level=min(5, max(1, int(step.get("level") or idx))),
                                question=q,
                                answer=a,
                                evidence=step_ev,
                            )
                        )

            parsed.append(
                Hypothesis(
                    cause=cause,
                    confidence=conf,
                    evidence=evidence,
                    five_whys=five_whys,
                )
            )

    if not parsed:
        parsed.append(
            Hypothesis(
                cause=fallback_summary or "Undetermined service degradation",
                confidence=0.4,
                evidence=fallback_evidence
                or ["Limited telemetry available in incident window"],
                five_whys=[],
            )
        )

    parsed.sort(key=lambda h: h.confidence, reverse=True)
    return parsed


def build_diagnosis(
    incident: IncidentWindow,
    raw_payload: dict[str, Any],
    provider_used: str,
    model_used: str,
    rag_references: list[str],
    redaction_applied: bool,
    injection_detected: bool,
    injection_findings: list[str],
) -> Diagnosis:
    """Assemble a validated, uncertainty-aware Diagnosis from LLM output."""
    summary = str(raw_payload.get("summary") or "").strip()
    if not summary:
        summary = f"Investigation of incident '{incident.title}' on service '{incident.service}'."

    base_evidence: list[str] = []
    for anomaly in incident.anomalies:
        base_evidence.append(
            f"Anomaly {anomaly.metric} (score={anomaly.score:.2f}, conf={anomaly.confidence:.2f})"
        )
    for pred in incident.predictions:
        base_evidence.append(
            f"Prediction {pred.metric} risk={pred.risk_score:.2f} over {pred.time_horizon}"
        )

    hypotheses = build_hypotheses(
        raw_payload.get("hypotheses"),
        fallback_summary=summary,
        fallback_evidence=base_evidence,
    )

    aggregated_evidence: list[str] = []
    seen: set[str] = set()
    for hyp in hypotheses:
        for ev in hyp.evidence:
            if ev not in seen:
                seen.add(ev)
                aggregated_evidence.append(ev)
    for ev in base_evidence:
        if ev not in seen:
            seen.add(ev)
            aggregated_evidence.append(ev)

    confidence = _clamp_confidence(
        raw_payload.get("confidence"),
        default=hypotheses[0].confidence,
    )
    uncertainty = ensure_explicit_uncertainty(
        str(raw_payload.get("uncertainty") or ""),
        confidence=confidence,
        incident=incident,
    )
    next_step = ensure_inspection_first_next_step(
        str(raw_payload.get("next_step") or ""),
        service=incident.service,
    )

    suggested_action = raw_payload.get("suggested_action_id")
    suggested_action_id: Optional[str] = (
        str(suggested_action).strip() if suggested_action else None
    )
    suggested_params = raw_payload.get("suggested_params")
    if not isinstance(suggested_params, dict):
        suggested_params = {}

    return Diagnosis(
        incident_id=incident.incident_id,
        service=incident.service,
        summary=summary,
        hypotheses=hypotheses,
        evidence=aggregated_evidence,
        confidence=confidence,
        uncertainty=uncertainty,
        next_step=next_step,
        suggested_action_id=suggested_action_id,
        suggested_params=suggested_params,
        rag_references=rag_references,
        provider_used=provider_used,
        model_used=model_used,
        redaction_applied=redaction_applied,
        injection_detected=injection_detected,
        injection_findings=injection_findings,
    )
