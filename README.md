# SENTORA

**SENT**inel **O**perations & **R**ecovery **A**gent

SENTORA is an AI-assisted operations system built for TRIVORA 2026 (Project
Sentinel). It detects abnormal behaviour, investigates causes, proposes recovery
plans, executes them under safeguards, and verifies service health.

```text
Detect -> Investigate -> Diagnose -> Plan -> Approve -> Recover -> Verify -> Learn
```

## What it does

| Stage | Capability |
|---|---|
| Monitor | Collects metrics, logs and health state from services (Prometheus + FastAPI instrumentation) |
| Detect | Isolation Forest anomaly detection plus trend-based failure prediction |
| Diagnose | LLM-assisted root cause analysis using correlated logs, metrics and the service dependency graph |
| Recover | Remediation plans with risk levels, approval gates and rollback steps |
| Verify | Post-fix health checks; failed fixes can trigger an alternative strategy |
| Remember | Incident history that informs future diagnoses |

## Safety model

- Recovery runs only against the demo environment owned by this project.
- Every action has a risk level. Disruptive actions wait for explicit human approval.
- Every action is written to an audit log and has a defined rollback.
- Operational data is redacted before it is sent to any AI model.

## Repository layout

```text
ai_engine/    anomaly detection and failure prediction
frontend/     React and Tailwind operations dashboard
monitoring/   telemetry helpers, Prometheus and alert rules
sentora/      demo services and process runtime backend
docs/         architecture and design notes
```

The frontend provides seven pages for overview, monitoring, predictions,
incidents, AI analysis, recovery and reports. Sample values are clearly marked
until the backend API is connected. See [frontend/README.md](frontend/README.md)
for local setup and API configuration.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the system design and
[DISCLOSURES.md](DISCLOSURES.md) for third-party tools and libraries.

## Status

Work in progress for the hackathon.

## License

See [LICENSE](LICENSE).
