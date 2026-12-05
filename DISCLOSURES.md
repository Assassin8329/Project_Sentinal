# Third-Party Disclosures

Per the hackathon rules, all existing libraries, APIs and tools used are listed
here. This file is updated as components are added.

## Libraries

| Name | Purpose |
|---|---|
| FastAPI | API framework for the demo service and control plane |
| prometheus-client | Exposing application metrics |
| NumPy | Numerical processing |
| scikit-learn | Isolation Forest anomaly detection |

## Tools and services

| Name | Purpose |
|---|---|
| Prometheus | Metrics collection and alert rules |
| Docker | Containerised demo environment |

## AI development tools

AI-assisted development tools were used during development, as permitted by the
event guidelines. All code is reviewed and can be explained by the team.

## Added in stage 2

| Name | Purpose |
|---|---|
| uvicorn | ASGI server for demo services |
| httpx | HTTP client for service calls and health probes |
| psutil | Real process memory and CPU readings |
| pytest | Test runner |

## Added in stages 3-7

| Name | Purpose |
|---|---|
| React, Vite, Tailwind CSS | Dashboard (teammate-built, in `frontend/`) |
| SQLite (Python standard library) | Incident history |
| OpenRouter API (optional) | LLM root cause analysis when `OPENROUTER_API_KEY` is set; model chosen by `SENTORA_LLM_MODEL` |
| Anthropic API (optional) | Alternative LLM provider when `ANTHROPIC_API_KEY` is set |
| Render (optional) | Cloud hosting target described in `docs/DEPLOYMENT.md` |
