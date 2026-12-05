# SENTORA Architecture

SENTORA runs a closed loop over a monitored environment: **detect, investigate, diagnose, plan,
approve, execute, verify, learn**. It is one deployable container: an API and engine, a React
dashboard, and the demo services it monitors and heals.

## Data flow

```mermaid
flowchart LR
  subgraph Env[Monitored environment - owned by SENTORA]
    GW[gateway] --> API[api] --> DB[db]
  end
  Env -- "metrics, health, logs" --> COL[Collector]
  COL --> DET[Detection: z-score + Isolation Forest]
  DET -- anomalies --> INC[Incident manager: correlate via dependency graph]
  INC --> INV[Investigator: logs + metrics + graph]
  INV -- "redacted evidence" --> DIA[Diagnostician: LLM, rules fallback]
  DIA -- "validated diagnosis" --> PLAN[Remediation planner]
  PLAN --> POL{Policy: risk level}
  POL -- "low" --> EXE[Executor: allow-listed actions]
  POL -- "medium / high" --> HUM[Human approval]
  HUM --> EXE
  EXE --> Env
  EXE --> VER[Verifier: live health checks]
  VER -- recovered --> STORE[(Incident store: SQLite)]
  VER -- "not recovered" --> PLAN
  STORE -- "past fixes" --> DIA
  STORE --> UI[Dashboard + reports]
```

## Components

| Component | Code | Role |
|---|---|---|
| Demo environment | `sentora/demo/service.py`, `sentora/topology.py` | Three real processes (gateway, api, db) with metrics, health, logs and injectable faults |
| Runtime backend | `sentora/runtime/backend.py` | Starts, stops, restarts and rolls back services; the single seam to swap for Docker/Kubernetes |
| Collector | `sentora/collector.py` | Polls health and metrics in parallel, keeps bounded history |
| Detection | `sentora/detection.py`, `ai_engine/` | Per-metric z-score vs learned baseline (primary), Isolation Forest (multivariate), trend forecast |
| Incident manager | `sentora/incidents.py` | Groups related alerts into one incident; picks the root candidate from the dependency graph |
| Root cause analysis | `sentora/rca.py` | Evidence gathering, redaction and prompt-injection guard, LLM chain (OpenRouter / Anthropic / router), rule-based fallback, schema and allow-list validation |
| Remediation | `sentora/remediation.py` | Risk policy, approval rules, circuit breaker, kill switch, audit, undo |
| Engine | `sentora/engine.py` | State machine per incident: Open, Investigating, Awaiting approval, Recovering, Verifying, Resolved or Escalated; alternative strategies when a fix fails |
| Store | `sentora/store.py` | Incidents, timeline events, actions; knowledge of past successful fixes |
| API | `sentora/api.py` | REST for the dashboard, reports, `/metrics` for Prometheus, control endpoints behind a token |
| Dashboard | `frontend/` | Overview, monitoring charts, incidents, AI analysis, recovery approvals, failure lab, reports |

Operations roles (Monitor, Investigator, Diagnostician, Remediation planner, Human approver,
Executor, Verifier, Orchestrator) are stages of one orchestrated pipeline. Only the Diagnostician
calls a language model; the rest is deterministic code, by design.

## Safety model

1. The AI proposes, code decides: AI output is validated against a schema and an allow-list
   (`restart`, `rollback`); anything else is rejected and rules take over.
2. Risk-based approval: low-risk actions run automatically; medium and high wait for a human, who
   cannot be the requester.
3. Circuit breaker per service, global pause switch, and every step is written to the audit timeline.
4. Verification before success: an incident resolves only after consecutive healthy checks; a failed
   fix triggers the next strategy, then escalation.
5. Data handling: logs are redacted (addresses, credentials) and filtered for prompt injection before
   reaching a model. Secrets live in environment variables, never in the repo or the frontend.
6. Scope: actions only ever target the demo services this project starts.

## Deployment, reliability and cost

- One container (`Dockerfile`): multi-stage build of the dashboard, then the Python API with the demo
  services as child processes. Deployed on Render's free tier (`render.yaml`); health check at
  `/api/v1/health`.
- Reliability: the engine loop survives errors in any tick; the AI layer is optional with a rule
  fallback; a free instance that sleeps relearns its baseline (about 20 s) on wake.
- Cost: no database service, no GPU. The only variable cost is the optional LLM call, made once per
  incident with a few KB of redacted evidence.
- Known limits: the demo environment is small (3 services); Docker/Kubernetes backends and Postgres
  are the intended production path; SQLite history is not persistent on free hosting.
