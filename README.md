# SENTORA

**SENT**inel **O**perations & **R**ecovery **A**gent

SENTORA is an AI-assisted autonomous operations system built for TRIVORA 2026
(Project Sentinel). It does more than raise alerts: it detects abnormal behaviour,
investigates the cause, proposes a recovery plan, executes it under safeguards,
and verifies that the service actually recovered.

```
Detect -> Investigate -> Diagnose -> Plan -> Approve -> Recover -> Verify -> Learn
```

## What it does

| Stage | Capability |
|---|---|
| Monitor | Collects metrics, logs and health state from services (Prometheus + FastAPI instrumentation) |
| Detect | Isolation Forest anomaly detection plus trend-based failure prediction |
| Diagnose | LLM-assisted root cause analysis using correlated logs, metrics and the service dependency graph |
| Recover | Remediation plans (restart, scale, rollback) with risk levels, approval gates and rollback steps |
| Verify | Post-fix health checks; failed fixes trigger an alternative strategy |
| Remember | Incident history that informs future diagnoses |

## Safety model

- Recovery runs only against the demo environment owned by this project.
- Every action has a risk level. Low-risk actions may auto-run; anything disruptive
  waits for explicit human approval.
- Every action is written to an audit log and has a defined rollback.
- Operational data is redacted before it is sent to any AI model.

## Repository layout

```
ai_engine/    anomaly detection and failure prediction
monitoring/   telemetry helpers, Prometheus and alert rules
docs/         architecture and design notes
```

More components (demo services, agents, remediation, dashboard, deployment) are
added stage by stage. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Status

Work in progress for the hackathon. Third-party tools and libraries are listed
in [DISCLOSURES.md](DISCLOSURES.md).

## License

See [LICENSE](LICENSE).
