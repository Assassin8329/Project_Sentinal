# AI Implementation

## Where AI is used

| Stage | Technique | Role |
|---|---|---|
| Detection | Per-metric z-score against a learned baseline, plus an Isolation Forest over whole samples | Flags abnormal behaviour; explainable, runs without an API |
| Prediction | Linear trend projection (`ai_engine/prediction.py`) | Estimates the chance a metric crosses a threshold soon; always shown as uncertain |
| Root cause analysis | Large language model (Claude via the Messages API), with a deterministic rule-based fallback | Reads correlated logs, metrics and the dependency graph and returns a diagnosis with ranked hypotheses and evidence |
| Remediation planning | Same reasoner | Proposes an ordered list of recovery strategies |
| Learning | Incident knowledge base | A fix that was verified for a past incident of the same signature is tried first next time |

## What the AI is NOT allowed to do

The model never executes anything. Its output is data that must pass validation
(`parse_diagnosis`): the category must be known, the service must exist, and every
action must be on the allow-list (`restart`, `rollback`). Anything else is rejected
and the system falls back to the rule-based reasoner. Risk level, approval and
execution are decided by code in `remediation.py`, not by the model.

## Responsible handling of operational data

- Logs are redacted (IP addresses, emails, key/token-like strings) before they are
  sent to a model.
- Only the last few relevant log lines and aggregate metrics are sent.
- Every diagnosis shows its evidence, a confidence value and which reasoner produced it.
- The dashboard labels AI output as advisory.

## Evaluation

`scripts/evaluate_ai.py` scores a reasoner on labelled incident cases
(`sentora/evaluation.py`): category accuracy, root-service accuracy, first-action
accuracy, and the number of unsafe outputs.

Current result for the rule-based reasoner: 10/10 on all measures, 0 unsafe outputs.
**Caveat:** the cases and the rules were written by the same team, so this is a
regression check, not independent validation. The evaluation exists mainly to
measure the LLM reasoner, whose output is not deterministic: run it with
`ANTHROPIC_API_KEY` set and compare. We also verify behaviour end to end by
running real failures (see DEMO.md), where recovery is checked by live health probes.

Safety is tested separately: invalid or unsafe model output is rejected
(`tests/test_core.py`), and a model failure falls back to rules.

## Limitations

- Detection learns its baseline in the first ~20 seconds, assuming the system is healthy then.
- The demo environment is small (3 services); correlation logic assumes a known dependency graph.
- Linear trend prediction misses sudden changes.
