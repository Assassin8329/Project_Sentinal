# Project Sentinel: Master Plan (Team Edition)

Combined from: sentinel-plan.md (our design decisions) and plan.md (team roadmap, stack, folder structure).

## Vision
Predict, detect, diagnose, recover, verify. Human approval gates every high-impact action.
Working title: Project Sentinel. Team draft brand: "Nexvanta". Pick one before the demo.

Complete workflow:
1. Monitor cloud infrastructure.
2. Collect metrics, logs, traces.
3. Predict potential failures (with risk estimate and time horizon).
4. Detect abnormal behaviour (ML).
5. Investigate incidents (Generative AI, evidence-based).
6. Identify possible root causes (confidence score, 5-Whys format).
7. Select an approved recovery strategy (allowlisted only).
8. Execute recovery.
9. Verify health.
10. Store the incident for learning.

## Stack (team plan, final)
- Frontend: React, Tailwind CSS
- Backend: Python, FastAPI
- ML: Scikit-learn (Isolation Forest), XGBoost or time-series methods
- GenAI: Gemini API
- Monitoring: Prometheus, OpenTelemetry, Grafana
- Database: PostgreSQL
- Knowledge: ChromaDB + RAG
- Containers: Docker, docker-compose
- Cloud: AWS (final week only, to control cost)

Dropped from earlier draft: Rust agent. Team plan uses Python. One language reduces risk in 10 weeks.

## Ownership at a glance
| Person | Area | Main folders |
|---|---|---|
| Shri | Backend, data, security, cloud | backend/, database/, docker-compose.yml, deploy |
| Rakesh | Frontend, UX, accessibility, reports | frontend/ |
| Subish | Monitoring, ML, prediction, test scenarios | monitoring/, ai_engine/anomaly_detection.py, ai_engine/prediction.py |
| Prem | GenAI, RAG, recovery engine, learning | ai_engine/llm_analysis.py, ai_engine/root_cause.py, recovery/, knowledge_base/ |

Shared: Week 1 setup (all), Week 9 integration (all), Week 10 testing (split per owner).

## Interface contracts (agree in Week 1)
- Subish -> Backend: anomaly and prediction records (JSON: service, metric, score, confidence, time_horizon, evidence).
- Subish -> Prem: incident window (metrics + log lines) for diagnosis.
- Prem -> Backend: diagnosis (summary, hypotheses, evidence, confidence, next_step).
- Prem -> Backend: recovery proposal (action_id from allowlist, params, risk level).
- Backend -> Rakesh: REST endpoints per the team plan. Rakesh builds against mock JSON first.
- Shri -> all: auth, DB schema, secrets handling.

## Safety rules (non-negotiable)
- LLM never runs shell commands. Only allowlisted action IDs.
- LLM output suggests. Code decides.
- Human approval for every high-impact action. Approvals expire. Requester cannot approve own request.
- Redact secrets before logs reach Gemini.
- Predictions show risk plus time horizon. Never "will fail."
- AI marks uncertain conclusions explicitly.
- API keys live in env vars, never in frontend.
- Append-only audit log for every action, approval, rejection.

## Shared folder structure
(See plan.md section 4. Owners listed in each teammate file.)

## Week-by-week (combined)
| Week | Phase | Lead | Support |
|---|---|---|---|
| 1 | Research and setup | All | Shri (repo, Docker) |
| 2 | Frontend dashboard | Rakesh | Shri (API mocks) |
| 3 | Backend | Shri | Rakesh (endpoint review) |
| 4 | Infrastructure monitoring | Subish | Shri (DB ingestion) |
| 5 | ML anomaly detection | Subish | Shri (API hook) |
| 6 | Predictive intelligence | Subish | Rakesh (predictions UI) |
| 7 | GenAI investigation | Prem | Subish (incident window) |
| 8 | Recovery engine | Prem | Shri (approval gate, audit log) |
| 9 | Integration and AWS | All | Shri (deploy lead) |
| 10 | Testing and docs | All | Per teammate file |

## Stretch goals (only after week 8 is green)
- Shadow testing of fixes before approval (Prem).
- Scenario generator: 5 failure types, scored (Subish).
- Learning from failed fixes and repeated incidents (Prem).
- Concept drift check on the baseline (Subish).
- Escalation timers and tiered alert routing (Prem).

## Open decisions for the team
1. Final name: Sentinel or Nexvanta.
2. Confirm Python over Rust.
3. Who owns the demo video script (suggest Rakesh).
4. Gemini free tier limits: check before Week 7.
5. AWS account owner and budget cap (suggest Shri).
