# Rehearsal Script (5 minutes)

Before presenting: `python -m sentora --fresh`, open http://127.0.0.1:8000, wait until the
header says "All systems operational" (about 20 seconds). Sidebar: set your name.

## 0:00 The problem (30 s)
"Monitoring tells engineers *that* something broke. They still spend the next 30 minutes finding
out why and fixing it. SENTORA does the detect, diagnose, fix and verify loop, with a human
approving anything risky."

## 0:30 The system, healthy (30 s) - Overview
- Dependency map: gateway -> api -> db, all green.
- "Each service is a real process emitting real metrics and logs. Failures I inject are real."

## 1:00 Failure 1: crash, needs approval (90 s) - Failure Lab
1. Inject **Service crash** into `db`.
2. Overview: map turns red along the chain; one incident, not three alerts.
3. "Detected by statistical baselines. Related alerts were grouped using the dependency graph."
4. Recovery page: the AI's diagnosis and the proposed fix (restart `db`, Medium risk) are waiting.
5. "It cannot approve its own action. A human does." Click **Approve**.
6. Watch the stepper: Recovering, Verifying, Resolved. "It only says resolved after 5 healthy checks."

## 2:30 Failure 2: the first fix fails (60 s)
1. Inject **Bad configuration** into `api`. (Use `SENTORA_REASONER=offline` for the restart-first
   story; with the live AI it usually goes straight to the rollback, which is also a good story.)
2. "A restart cannot fix a bad config." Show the incident timeline: strategy failed, alternative proposed.

## 3:30 Failure 3: fully autonomous (30 s)
Inject **Memory leak**. Low-risk restart is auto-approved by policy; no human involved.

## Optional: traffic surge (45 s)
Inject **Traffic surge** into `db`. "Unusual traffic is detected, but demand is not a defect: a restart
would not help." The AI diagnoses `traffic_surge` and proposes **Scale out** (2x capacity, capped at 4x). Approve it.

## 4:00 Proof (60 s)
- **Incidents** > open one: AI diagnosis with evidence and confidence, actions, audit timeline,
  **Download report**. **Reports** > Export audit log (CSV) for compliance.
- **Monitoring**: the spike, the shaded incident window, the recovery.
- **Reports**: measured recovery time. Nothing is sample data.

## Say this about safety (judges look for it)
- AI output is validated; only `restart` and `rollback` exist; the AI never runs anything.
- Risk-based approval, requester cannot self-approve, circuit breaker, pause switch, full audit log.
- Logs are redacted and prompt-injection filtered before reaching a model.
- Actions only ever touch the demo services this project starts.

## Likely questions
- **What is the AI actually doing?** Reading correlated logs and metrics plus the dependency graph,
  ranking root causes with evidence and confidence, and proposing ordered strategies.
- **What if the AI is wrong or unavailable?** Validation rejects unsafe output and rules take over;
  verification catches a wrong fix and moves to the next strategy, then a human.
- **How do you know it works?** Labelled evaluation (honestly caveated in docs/AI.md) and
  repeatable failure runs verified by live health probes.
- **What would change in production?** A Docker/Kubernetes backend behind the same interface,
  Postgres, real Prometheus targets.

## Requirements checklist (from the brief)

| Requirement | Where |
|---|---|
| Monitoring, logs, metrics, status | Overview, Monitoring |
| Anomaly detection (statistical + ML) | `sentora/detection.py`, `ai_engine/` |
| Root cause analysis with evidence, correlation, dependencies | `sentora/rca.py`, `sentora/incidents.py`, AI Analysis page |
| Recommend and execute recovery, records, human approval | Recovery page, `sentora/remediation.py` |
| Verify recovery, alternative strategies, history | `sentora/engine.py`, bad-config scenario, Incidents |
| Dashboard: incidents, RCA, actions, timelines, reports | Dashboard, **Download report** |
| Predictive detection, dependency map, prioritisation, knowledge base | Predictive AI, Overview, P1-P3 badges, `successful_resolutions` |
| Generative AI + evaluation + responsible handling | `docs/AI.md`, `scripts/evaluate_ai.py` |
| Cloud deployment | `docs/DEPLOYMENT.md` (**you must deploy it**) |
| Disclosures, architecture, source, setup | `DISCLOSURES.md`, `docs/ARCHITECTURE.md`, `README.md` |
