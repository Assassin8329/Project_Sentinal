# Cloud Deployment (free)

The whole system (API, engine, dashboard and the monitored demo services) ships as
**one container** defined in `Dockerfile`. Nothing here needs a paid plan.

## Render (free web service)

Render's free tier runs Docker with no credit card (as of late 2026 per Render's docs; confirm at
signup). Limits: 512 MB RAM, 0.1 CPU, sleeps after ~15 minutes idle (about a minute to wake), and
the local disk is wiped on redeploy.

1. Create a free account at render.com and connect GitHub. Render must be allowed to read the repo;
   a private repo owned by another GitHub user needs the owner to authorise Render (or use a copy
   of the repo under your own account).
2. New > Blueprint, select the repo. `render.yaml` configures the service (Docker, health check,
   a generated `SENTORA_API_TOKEN`, and a smaller memory-leak demo for the 512 MB limit).
3. `OPENROUTER_API_KEY` is optional. Leave it empty (or any placeholder; values not starting with
   `sk-or-` are ignored) and the rule-based reasoner is used. To enable the LLM for a demo, add the
   key in the service's Environment tab shortly before presenting (Render restarts the service).
   Never commit it. Optionally set `SENTORA_LLM_MODEL`.
4. Open the service URL. The dashboard asks for `SENTORA_API_TOKEN` (shown in the Environment tab)
   the first time you use a control. After a wake-up it spends ~20 s learning its baseline.

**Not verified:** this image has not been built or run on Render, and 0.1 CPU may make timing noisy.
Do a full rehearsal on the live URL before presenting, and wake the service first.

Hugging Face Docker Spaces now require a paid PRO plan, so they are not a free option.

## Run the container locally

```bash
docker build -t sentora .
docker run -p 8000:8000 -e SENTORA_API_TOKEN=demo sentora
```

## Architecture, reliability and cost notes

- **One small container:** services use ~70 MB each, so a free tier is enough. No managed
  database is used; incident history is SQLite.
- **Reliability:** the engine loop survives errors in any tick; the AI layer is optional
  (rule fallback); a container health check watches the API; recovery has a circuit breaker.
- **Cost:** the only paid-per-use part is the optional LLM call. It happens once per incident
  with a few KB of redacted evidence, so a full demo costs a fraction of a cent.
- **Scaling path:** `sentora/runtime/backend.py` is the seam for a Docker/Kubernetes backend,
  and the store can move to Postgres. Metrics for SENTORA itself are exposed at `/metrics`.
- **Limits:** free tiers can restart instances, and SQLite is not persistent there, so incident
  history may reset. The deployment has not been load-tested.
