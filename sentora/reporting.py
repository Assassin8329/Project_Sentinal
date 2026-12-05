"""Post-incident report generation (Markdown), built only from recorded facts."""

from __future__ import annotations

from datetime import datetime, timezone

from sentora.topology import SERVICES, dependents_of

USER_FACING = {"gateway"}

ROLES = {
    "Monitor": "Watches telemetry and flags statistical anomalies",
    "Investigator": "Collects logs, metrics and the dependency graph as evidence",
    "Diagnostician": "Ranks root causes with evidence (the only role that uses the LLM)",
    "Remediation planner": "Chooses allow-listed actions and assigns risk",
    "Human approver": "Approves or rejects medium and high-risk actions",
    "Executor": "Runs the approved action against the demo environment",
    "Verifier": "Confirms recovery with live health checks or switches strategy",
    "Orchestrator": "Escalates to a human when automation is exhausted",
}


def actor_of(text: str) -> str:
    """Which operations role an incident event belongs to."""
    t = text.lower()
    if t.startswith(("anomaly detected", "also affected")) or " also affected" in t:
        return "Monitor"
    if t.startswith("investigation"):
        return "Investigator"
    if t.startswith("root cause"):
        return "Diagnostician"
    if t.startswith("proposed") or t.startswith("proposal"):
        return "Remediation planner"
    if " approved:" in t or " rejected:" in t or t.startswith("rejected by human"):
        return "Human approver"
    if t.startswith(("executed", "undid", "action blocked", "execution failed")):
        return "Executor"
    if t.startswith(("recovery verified", "recovery did not", "previous strategy failed")):
        return "Verifier"
    if t.startswith("escalated"):
        return "Orchestrator"
    return "System"


def priority_of(incident: dict) -> dict:
    """Rank an incident by severity, blast radius and whether users are affected."""
    affected = incident["affected"]
    user_facing = bool(USER_FACING & set(affected))
    downstream = len({d for s in affected for d in dependents_of(s)} | set(affected))
    score = (3 if incident["severity"] == "Critical" else 1) + min(len(affected), 3) + (2 if user_facing else 0)
    level = "P1" if score >= 7 else "P2" if score >= 4 else "P3"
    return {"priority": level, "score": score, "userFacing": user_facing, "servicesImpacted": downstream,
            "impact": ("User-facing traffic affected. " if user_facing else "Internal services only. ")
            + f"{len(affected)} of {len(SERVICES)} services impacted."}


def _ts(value: float | None) -> str:
    return datetime.fromtimestamp(value, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC") if value else "n/a"


def incident_report(incident: dict, events: list[dict], actions: list[dict]) -> str:
    d = incident.get("diagnosis") or {}
    pr = priority_of(incident)
    duration = (incident["closed"] - incident["opened"]) if incident.get("closed") else None
    lines = [
        f"# Incident report {incident['id']}: {incident['title']}", "",
        "| | |", "|---|---|",
        f"| Status | {incident['status']} |",
        f"| Severity / priority | {incident['severity']} / {pr['priority']} |",
        f"| Opened | {_ts(incident['opened'])} |",
        f"| Closed | {_ts(incident.get('closed'))} |",
        f"| Time to recover | {f'{duration:.0f} s' if duration is not None else 'still open'} |",
        f"| Services affected | {', '.join(incident['affected'])} |", "",
        "## Impact", pr["impact"], "",
        "## Root cause analysis",
        d.get("summary", "No diagnosis was recorded."), "",
    ]
    if d:
        lines += [f"*Produced by `{d.get('reasoner')}` with {round(d.get('confidence', 0) * 100)}% confidence. "
                  "AI output is advisory and was validated against an action allow-list.*", ""]
        if d.get("hypotheses"):
            lines += ["### Hypotheses and evidence"]
            lines += [f"{i}. **{h['title']}** ({round(h['confidence'] * 100)}%): {h['evidence']} *(source: {h['source']})*"
                      for i, h in enumerate(d["hypotheses"], 1)]
            lines.append("")
    lines += ["## Recovery actions"]
    if actions:
        lines += ["| ID | Action | Risk | Requested by | Approved by | Outcome |", "|---|---|---|---|---|---|"]
        lines += [f"| {a['id']} | {a['params'].get('label', a['kind'])} | {a['risk']} | {a['requested_by']} | "
                  f"{a['approved_by'] or 'n/a'} | {a['state']} |" for a in reversed(actions)]
    else:
        lines.append("No recovery action was proposed.")
    lines += ["", "## Timeline (oldest first)"]
    lines += [f"- `{_ts(e['ts'])}` *[{actor_of(e['text'])}]* **{e['text']}**" + (f": {e['detail']}" if e["detail"] else "") for e in reversed(events)]
    outcome = {"Resolved": "Recovery was verified by consecutive healthy checks.",
               "Escalated": "Automated recovery did not succeed; the incident was escalated to a human."}.get(
        incident["status"], "The incident is still in progress.")
    lines += ["", "## Outcome", outcome, "", "---", "*Generated by SENTORA from the recorded incident log.*"]
    return "\n".join(lines) + "\n"
