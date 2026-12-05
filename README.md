# SENTORA

**SENT**inel **O**perations & **R**ecovery **A**gent

SENTORA is an AI-assisted operations system built for TRIVORA 2026 (Project
Sentinel). It detects abnormal behaviour, investigates causes, proposes recovery
plans, executes them under safeguards, and verifies service health.

**Live demo:** https://sentora-m7xg.onrender.com (free tier; the first load can take about a minute while it wakes up)

```text
Detect -> Investigate -> Diagnose -> Plan -> Approve -> Recover -> Verify -> Learn
```

## What it does

| Stage | Capability |
|---|---|
| Monitor | Collects metrics, logs and health state from services (Prometheus + FastAPI instrumentation) |
| Detect | Per-metric baselines (z-score) plus Isolation Forest, trend-based failure prediction, and traffic-pattern awareness (a surge explains an incident but never raises one alone) |
| Diagnose | LLM-assisted root cause analysis using correlated logs, metrics and the service dependency graph |
| Recover | Restart, rollback and scale-out actions with risk levels, approval gates, a circuit breaker, a pause switch and undo |
| Verify | Post-fix health checks; failed fixes can trigger an alternative strategy |
| Remember | Incident history that informs future diagnoses |

## About the data

Nothing on the dashboard is hard-coded sample data. The demo services (gateway, api, db) are real
processes; latency, errors, CPU, memory and request rate are measured from them. The workload is
simulated: a load generator sends traffic with a daily wave, random jitter and occasional bursts, and
failures are injected on purpose from the Failure Lab. Recovery acts only on these demo services.
Detection, diagnosis, approvals and the audit trail all run on those live measurements.

### Richer local topology

By default SENTORA runs three services, which fits a small free host. For a bigger local demo run
five services (gateway, api, auth, cache, db) with a branching dependency graph:

```bash
SENTORA_PROFILE=extended python -m sentora --fresh      # PowerShell: $env:SENTORA_PROFILE="extended"
```

## Safety model

- Recovery runs only against the demo environment owned by this project.
- Every action has a risk level. Disruptive actions wait for explicit human approval.
- Every action is written to an audit log and has a defined rollback.
- Scale-out is capped at 4x baseline capacity, and the API rate-limits state-changing calls and sends security headers.
- The full audit trail can be exported as CSV or JSON (`/api/v1/audit`).
- Operational data is redacted before it is sent to any AI model.

## Quick start

Requirements: Python 3.12+, Node 20+ (only to rebuild the dashboard).

```bash
pip install -r requirements-dev.txt
python -m sentora                 # API + monitored demo services on http://127.0.0.1:8000
```

Open http://127.0.0.1:8000 for the dashboard (build it once with
`cd frontend && npm install && VITE_USE_SAMPLE_DATA=false VITE_API_BASE_URL= npm run build`).
The system spends ~20 seconds learning what "normal" looks like, then it is armed.

Run a failure end to end from the command line:

```bash
python scripts/run_scenario.py bad_deploy api   # also: crash, memory_leak, latency, cpu_spike, traffic_surge
python scripts/evaluate_ai.py                   # score the AI reasoner on labelled incidents
python -m pytest                                # unit tests
```

For AI root cause analysis, copy `.env.example` to `.env` and set `OPENROUTER_API_KEY`
(optionally `SENTORA_LLM_MODEL`); Gemini, Anthropic and other providers also work through
the multi-provider router. `.env` is git-ignored. Without a key a deterministic rule-based
reasoner is used, so the demo always works. Start clean with `python -m sentora --fresh`.

Then open **Failure Lab** in the dashboard, inject a failure, and watch SENTORA recover.

See [docs/DEMO.md](docs/DEMO.md) for the walkthrough, [docs/AI.md](docs/AI.md) for
the AI design and evaluation, and [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for the cloud setup.

## Repository layout

```
sentora/        API, engine, detection, root cause analysis, remediation, demo services
ai_engine/      anomaly detection and failure prediction models
monitoring/     telemetry helpers, Prometheus and alert rules
frontend/       React dashboard
scripts/        scenario runner and AI evaluation
tests/          unit tests
docs/           architecture, AI, demo and deployment notes
```

## Team

- Rakesh P     [@RakeshP-ai](https://github.com/RakeshP-ai)
- Shricharan S [@Assassin8329](https://github.com/Assassin8329)
- Subish M     [@subish011](https://github.com/subish011)
- Prem S       [@prem3430](https://github.com/prem3430)

## Status

Hackathon prototype. Third-party tools and libraries are listed in
[DISCLOSURES.md](DISCLOSURES.md).

## License

See [LICENSE](LICENSE).
