# Subish: Monitoring, ML Detection, Prediction, Test Scenarios

Role: Monitoring lead, ML lead. Owns the signal path from infrastructure to detection.
Owns: monitoring/, ai_engine/anomaly_detection.py, ai_engine/prediction.py, tests/test_ml.py.

## Week 1 (shared setup)
- Install Prometheus, Grafana, OpenTelemetry locally.
- Confirm Python environment and scikit-learn install.
- Pick the demo app (a small FastAPI service with a known failure mode).

## Week 2 (support frontend)
- Provide sample metric JSON that matches the Monitoring page.

## Week 3 (support backend)
- Confirm metric and anomaly schemas with Shri.

## Week 4 (lead: monitoring)
- Prometheus scrape config in monitoring/prometheus.yml.
- Alert rules in monitoring/alerts.yml.
- OpenTelemetry instrumentation in monitoring/telemetry.py for the demo app.
- Collect: CPU, memory, disk, network, HTTP response time, API error rate, application logs.
- Grafana dashboard for raw signals (internal use).
- Health check endpoints on the demo app.

## Week 5 (lead: ML detection)
- Collect normal baseline data (at least several hours of traffic).
- Generate controlled abnormal scenarios: CPU spike, memory leak, latency rise, error burst.
- Preprocess features: rolling windows, rates, ratios.
- Train Isolation Forest (contamination around 0.05, fixed random_state).
- Add confidence score to each anomaly (distance from decision boundary, scaled 0 to 1).
- Evaluate precision, recall, false positive rate on held-out scenarios.
- Expose anomaly results through a function Shri's API can call.

Core snippet (starting point):
```python
from sklearn.ensemble import IsolationForest
model = IsolationForest(contamination=0.05, random_state=42)
model.fit(training_data)
```

## Week 6 (lead: prediction)
- Time-series forecasting on memory, CPU, latency, error rate.
- Start with moving averages and linear trend. XGBoost only if time allows.
- Risk score output: risk level, time horizon (for example "next 30 minutes"), supporting evidence.
- Predictions must say "risk of" and show evidence. Never "will fail."
- Concept drift check: compare recent window to baseline (KS test). Trigger baseline refresh only if drift persists.

## Week 7 (support Prem)
- Build the incident window: metrics slice plus relevant log lines, redacted, for diagnosis.

## Week 8
- Support recovery testing: produce failure scenarios that trigger the recovery path.

## Week 9 (integration)
- Connect detection and prediction to backend.
- Confirm end-to-end: failure -> anomaly -> incident created.

## Week 10 (testing)
- Run the test matrix: high CPU, memory pressure, service unavailable, database connection error, API failure.
- Measure: precision, recall, false positive rate, MTTD, prediction performance.
- Write the ML section of the report: models used, why, evaluation, limits.

## Stretch (after week 8 is green)
- Scenario generator: 5 failure types, scored (survival, time to detect, false alarms).
- Alert grouping: merge related alerts into one incident.

## Deliverables
- Prometheus and OpenTelemetry integration.
- Isolation Forest detector with confidence scores.
- Risk-based prediction with time horizon.
- Test results for ML and monitoring.
- ML and monitoring report section.

## Done means
- Injected CPU spike produces an anomaly within the target time.
- Predictions show a time horizon and evidence.
- Test results table complete.
