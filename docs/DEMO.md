# Reproducible Demo

Environment: three demo services (`gateway` -> `api` -> `db`) run as local processes
under SENTORA's control. Failures are injected only into these services.

## Start

Use `--fresh` to clear incident history from earlier runs:

```bash
python -m sentora --fresh
```

Wait ~20 s ("learning" turns false at `/api/v1/health`), then open http://127.0.0.1:8000.

## Scenarios

| Scenario | Injected into | What SENTORA does | Approval |
|---|---|---|---|
| `bad_deploy` | api | Detects errors, reads the "known regression" log and release version, proposes **rollback** to the stable release | Required (Medium) |
| `crash` | db | Detects outage, groups api and gateway alerts into one incident, finds db as root, proposes **restart** | Required (db is stateful) |
| `memory_leak` | api | Sees memory climbing and GC-pressure logs, restarts the service | Auto (Low) |
| `cpu_spike` | api | Sees CPU saturation, restarts | Auto (Low) |
| `traffic_surge` | db | Sees request rate far above the db's 20 rps capacity with healthy errors, memory and CPU. Diagnoses demand (not a defect) and proposes **scale out** to 2x capacity; a restart would not help | Required (db is stateful) |
| `latency` | gateway | Sees slowness with no resource cause, lowest-risk restart | Auto (Low) |

## Trigger from the API

```bash
curl -X POST localhost:8000/api/v1/demo/scenarios -H 'Content-Type: application/json' \
     -d '{"scenario":"crash","service":"db"}'
curl localhost:8000/api/v1/recovery/actions                       # see the proposal
curl -X POST localhost:8000/api/v1/recovery/actions/ACT-001/approve \
     -H 'Content-Type: application/json' -d '{"approver":"YourName"}'
```

If `SENTORA_API_TOKEN` is set, add `-H 'X-Sentora-Token: <token>'` to POST requests.

## Or run one from the command line

```bash
python scripts/run_scenario.py bad_deploy api
```

It prints the incident timeline: detection, investigation, diagnosis, approval,
execution and verified recovery. Typical times on a laptop: 8-21 seconds.

## What to point out

1. One incident, not three alerts: correlated using the dependency graph.
2. The diagnosis cites evidence and a confidence value.
3. A medium-risk action waits; the requester cannot approve its own action.
4. After the fix the system checks health for 5 consecutive probes before saying "Resolved".
5. If a fix fails, it tries the next strategy, then escalates to a human.
6. Kill switch: `POST /api/v1/control/pause`.

## Using the dashboard (no terminal needed)

1. Open **Failure Lab**, pick a failure and a service, and select **Inject failure**.
2. Watch **Overview**: the dependency map turns red along the failing chain and the
   incident stepper advances (Detected, Investigating, Awaiting approval, Recovering,
   Verifying, Resolved).
3. For medium-risk fixes, go to **Recovery** and select **Approve**. Your name is the
   one shown in the sidebar (select it to change it); it is recorded in the audit trail.
4. Open the incident (**Incidents**) for the AI diagnosis, evidence, actions and timeline.
5. **Monitoring** shows the spike, the shaded incident window and the recovery.
6. **Pause automation** is the kill switch; **Reset environment** returns the demo to a clean state.
