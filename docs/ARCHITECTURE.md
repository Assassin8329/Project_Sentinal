# SENTORA Architecture

## Data flow

```
 Demo services (web, api, db)
        | metrics / logs / health
        v
 Telemetry collector  ---->  Anomaly detection (Isolation Forest + trend)
                                     | anomaly events
                                     v
                         Incident manager (correlate, prioritise)
                                     |
                                     v
                 Investigation agent  <-- logs, metrics, dependency graph
                                     |
                                     v
                    Diagnosis agent (LLM, evidence-cited)
                                     |
                                     v
                    Remediation planner (risk level + rollback)
                          |                       |
                     low risk                high risk
                          |                       |
                     auto-execute          human approval
                          \                       /
                           v                     v
                           Executor (Docker, allow-listed actions)
                                     |
                                     v
                           Verifier (health re-check)
                          |                       |
                      recovered             not recovered
                          |                       |
                  Incident history        alternative strategy
```

## Components

- **Demo environment** - small containerised services with a fault injector
  (CPU/memory pressure, crashes, slow dependency, bad deploy).
- **Monitoring** - Prometheus scraping and FastAPI instrumentation (`monitoring/`).
- **Detection** - statistical and ML detection (`ai_engine/`).
- **Agents** - monitor, investigator, diagnostician and remediator roles.
- **Executor** - runs only allow-listed actions against owned containers.
- **Dashboard** - service health, incident timeline, AI explanation, actions.

## Design principles

1. Detection is statistical and explainable; the LLM explains and plans, it does
   not execute.
2. The executor accepts only a fixed set of actions, never free-form commands.
3. AI recommendations are evaluated against a labelled incident set.
4. Everything is auditable.
