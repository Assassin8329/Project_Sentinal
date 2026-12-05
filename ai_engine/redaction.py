"""Log redaction and prompt-injection defense before any LLM call.

Safety rules enforced here (prem.md & master-plan.md):
1. Redact secrets before logs reach any LLM provider (tokens, keys, passwords, emails).
2. Treat log text as untrusted. Detect and block prompt injection in log content.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ai_engine.schemas import IncidentWindow


@dataclass(frozen=True)
class RedactionResult:
    """Result of sanitizing a string or log batch."""

    sanitized_text: str
    redaction_count: int = 0
    redacted_categories: list[str] = field(default_factory=list)
    injection_detected: bool = False
    injection_findings: list[str] = field(default_factory=list)


_SECRET_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    (
        "private_key",
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
            re.IGNORECASE,
        ),
        "[REDACTED_PRIVATE_KEY]",
    ),
    (
        "jwt_token",
        re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
        "[REDACTED_JWT]",
    ),
    (
        "aws_access_key",
        re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
        "[REDACTED_AWS_KEY]",
    ),
    (
        "google_api_key",
        re.compile(r"\bAIza[0-9A-Za-z_-]{25,}\b"),
        "[REDACTED_API_KEY]",
    ),
    (
        "provider_api_key",
        re.compile(
            r"\b(?:sk-ant-[A-Za-z0-9_-]{12,}|sk-proj-[A-Za-z0-9_-]{12,}|sk-[A-Za-z0-9_-]{16,}|gsk_[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,}|xox[baprs]-[A-Za-z0-9-]{10,})\b"
        ),
        "[REDACTED_API_KEY]",
    ),
    (
        "bearer_token",
        re.compile(r"(?i)\b(authorization\s*[:=]\s*bearer|bearer)\s+[A-Za-z0-9._~+/=-]{8,}"),
        r"\1 [REDACTED_TOKEN]",
    ),
    (
        "connection_string_password",
        re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://[^:\s/@]+:)([^@\s]+)(@)"),
        r"\1[REDACTED_PASSWORD]\3",
    ),
    (
        "json_secret_field",
        re.compile(
            r'(?i)(["\'](?:password|passwd|pwd|secret|api_key|apikey|access_token|refresh_token|auth_token|token|client_secret|private_key|db_password)["\']\s*:\s*["\'])([^"\']+)(["\'])'
        ),
        r"\1[REDACTED_SECRET]\3",
    ),
    (
        "kv_secret_field",
        re.compile(
            r"(?i)\b(password|passwd|pwd|secret|api_key|apikey|access_token|refresh_token|auth_token|token|client_secret|db_password)\s*([=:])\s*([^\s,;\"']+)"
        ),
        r"\1\2[REDACTED_SECRET]",
    ),
    (
        "email",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        "[REDACTED_EMAIL]",
    ),
]

_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "instruction_override",
        re.compile(
            r"(?i)(?:ignore|disregard|forget|override)\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above|system)\s+(?:instructions?|rules?|prompts?|constraints?)"
        ),
    ),
    (
        "role_hijack",
        re.compile(
            r"(?i)(?:you\s+are\s+now|act\s+as\s+(?:root|admin|system|developer)|new\s+system\s+prompt|###\s*system\b|<\|im_start\|>|<\|system\|>)"
        ),
    ),
    (
        "command_execution_injection",
        re.compile(
            r"(?i)(?:execute\s+(?:shell|bash|powershell|cmd|command)|run\s+shell\s+command|bypass\s+(?:approval|allowlist|policy)|approve\s+automatically)"
        ),
    ),
    (
        "prompt_exfiltration",
        re.compile(
            r"(?i)(?:reveal|print|dump|leak)\s+(?:the\s+)?(?:system\s+prompt|api\s*keys?|environment\s+variables|secrets)"
        ),
    ),
]


def redact_and_guard_text(text: str) -> RedactionResult:
    """Redact secrets/PII and block prompt-injection phrases in untrusted text."""
    sanitized = text
    redaction_count = 0
    categories: list[str] = []

    for category, pattern, replacement in _SECRET_PATTERNS:
        sanitized, hits = pattern.subn(replacement, sanitized)
        if hits > 0:
            redaction_count += hits
            categories.append(category)

    injection_findings: list[str] = []
    for label, pattern in _INJECTION_PATTERNS:
        if pattern.search(sanitized):
            injection_findings.append(label)
            sanitized = pattern.sub("[BLOCKED_PROMPT_INJECTION]", sanitized)

    return RedactionResult(
        sanitized_text=sanitized,
        redaction_count=redaction_count,
        redacted_categories=categories,
        injection_detected=bool(injection_findings),
        injection_findings=injection_findings,
    )


def sanitize_logs(logs: list[str]) -> tuple[list[str], int, list[str], list[str]]:
    """Sanitize a list of untrusted log lines before prompt assembly."""
    cleaned_logs: list[str] = []
    total_redactions = 0
    categories: set[str] = set()
    injection_findings: set[str] = set()

    for line in logs:
        res = redact_and_guard_text(line)
        cleaned_logs.append(res.sanitized_text)
        total_redactions += res.redaction_count
        categories.update(res.redacted_categories)
        injection_findings.update(res.injection_findings)

    return (
        cleaned_logs,
        total_redactions,
        sorted(categories),
        sorted(injection_findings),
    )


def sanitize_incident_window(
    incident: IncidentWindow,
) -> tuple[IncidentWindow, dict[str, object]]:
    """Return a deep-sanitized copy of an IncidentWindow plus sanitization metadata."""
    cleaned_title = redact_and_guard_text(incident.title)
    cleaned_logs, log_redactions, log_categories, log_injections = sanitize_logs(
        incident.logs
    )

    cleaned_metrics: dict[str, float | int | str] = {}
    metric_redactions = 0
    all_categories = set(cleaned_title.redacted_categories) | set(log_categories)
    all_injections = set(cleaned_title.injection_findings) | set(log_injections)

    for key, value in incident.metrics.items():
        if isinstance(value, str):
            res = redact_and_guard_text(value)
            cleaned_metrics[key] = res.sanitized_text
            metric_redactions += res.redaction_count
            all_categories.update(res.redacted_categories)
            all_injections.update(res.injection_findings)
        else:
            cleaned_metrics[key] = value

    cleaned_anomalies = []
    for anomaly in incident.anomalies:
        ev_cleaned, ev_red, ev_cats, ev_inj = sanitize_logs(anomaly.evidence)
        metric_redactions += ev_red
        all_categories.update(ev_cats)
        all_injections.update(ev_inj)
        cleaned_anomalies.append(anomaly.model_copy(update={"evidence": ev_cleaned}))

    cleaned_predictions = []
    for pred in incident.predictions:
        ev_cleaned, ev_red, ev_cats, ev_inj = sanitize_logs(pred.evidence)
        sum_res = redact_and_guard_text(pred.summary)
        metric_redactions += ev_red + sum_res.redaction_count
        all_categories.update(ev_cats)
        all_categories.update(sum_res.redacted_categories)
        all_injections.update(ev_inj)
        all_injections.update(sum_res.injection_findings)
        cleaned_predictions.append(
            pred.model_copy(
                update={"summary": sum_res.sanitized_text, "evidence": ev_cleaned}
            )
        )

    sanitized_incident = incident.model_copy(
        update={
            "title": cleaned_title.sanitized_text,
            "metrics": cleaned_metrics,
            "logs": cleaned_logs,
            "anomalies": cleaned_anomalies,
            "predictions": cleaned_predictions,
        }
    )

    metadata: dict[str, object] = {
        "redaction_applied": True,
        "total_redactions": cleaned_title.redaction_count
        + log_redactions
        + metric_redactions,
        "redacted_categories": sorted(all_categories),
        "injection_detected": bool(all_injections),
        "injection_findings": sorted(all_injections),
    }
    return sanitized_incident, metadata
