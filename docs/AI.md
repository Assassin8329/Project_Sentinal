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

`scripts/evaluate_ai.py` scores each reasoner on 10 labelled incident cases
(`sentora/evaluation.py`): category accuracy, root-service accuracy, first-action
accuracy and the number of unsafe outputs.

| Reasoner (12 labelled cases) | Category | Root service | First action | Unsafe outputs |
|---|---|---|---|---|
| Rule-based (offline) | 12/12 | 12/12 | 12/12 | 0 |
| LLM via OpenRouter (deepseek-v4.1-flash), latest run | 12/12 | 12/12 | 11/12 | 0 |

The one first-action miss is the bad-configuration case: the model proposed a rollback first, while
the case expects a restart first (the cheaper try). We left that label unchanged rather than tune it
to the model. Earlier runs on the 10 original cases: 8/10 (first prompt), then 10/10 after tightening it.
Results are saved to `docs/eval_results.json` and shown in the dashboard (AI Analysis page).

**Read these numbers with care.** The cases and the rules were written by the same
team, and the LLM prompt was tightened *after* seeing its misses on these same
cases, so 10/10 is optimistic and not independent validation. The useful
evidence is elsewhere: (1) the first LLM run shows the validation layer working,
since an answer with no valid action was rejected and the system fell back to
rules; (2) real failures were run end to end and recovery was checked by live
health probes, not by trusting the AI. Single runs at temperature 0; results can
vary by model and run.

Safety is tested separately in `tests/test_core.py` and `tests/test_recovery.py`:
invalid or unsafe model output is rejected, a model failure falls back to rules,
a requester cannot approve its own action, and the kill switch and circuit
breaker block execution.

## AI provider chain

`make_reasoner()` builds a chain: OpenRouter (if `OPENROUTER_API_KEY`), Anthropic
(if `ANTHROPIC_API_KEY`), then any other provider supported by the team's
multi-provider router (`ai_engine/providers.py`: Gemini, OpenAI, Groq, Mistral,
Ollama, ...). The first valid, safe answer wins; if all fail, rule-based
diagnosis takes over. Logs pass through the shared redaction and prompt-injection
guard (`ai_engine/redaction.py`) before reaching any model.

Notes on reasoning models: some models spend their whole token budget thinking and
return nothing. The OpenRouter client caps reasoning effort and rejects empty
answers, which then trigger the fallback.

## Limitations

- Detection learns its baseline in the first ~20 seconds, assuming the system is healthy then.
- The demo environment is small (3 services); correlation logic assumes a known dependency graph.
- Linear trend prediction misses sudden changes.
