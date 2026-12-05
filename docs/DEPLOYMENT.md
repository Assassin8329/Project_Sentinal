# Cloud Deployment (free)

The whole system (API, engine, dashboard and the monitored demo services) ships as
**one container** defined in `Dockerfile`. Nothing here needs a paid plan.

## Option A: Hugging Face Spaces (recommended)

Free, runs Docker, no credit card needed as far as we know (confirm at signup).

1. Create a free account at huggingface.co and a **Space**: SDK = *Docker*, visibility = *Public*.
2. Create an access token with **write** access (Settings > Access Tokens).
3. In the Space, open *Settings > Variables and secrets* and add secrets:
   - `OPENROUTER_API_KEY`: your OpenRouter key (optional; without it the rule-based reasoner is used)
   - `SENTORA_API_TOKEN`: any long random string. It protects approve/reject, failure
     injection and pause. The dashboard asks for it the first time you use a control.
   - optional variable `SENTORA_LLM_MODEL`
4. From the repo root, publish (your token stays in your shell):

   ```powershell
   $env:HF_TOKEN = "hf_xxx"
   python scripts/deploy_huggingface.py YOUR-USERNAME/YOUR-SPACE
   ```

5. The Space builds the image (a few minutes) and serves the dashboard at
   `https://huggingface.co/spaces/YOUR-USERNAME/YOUR-SPACE` (use the "Direct URL" for a full-page view).

## Option B: Render (free web service)

1. Make the GitHub repo reachable by your Render account (the repo owner connects it, or fork it).
2. New > Blueprint > pick the repo. `render.yaml` configures the service.
3. Add `OPENROUTER_API_KEY` in the Render environment.

Free Render services sleep after ~15 minutes idle (first request takes about a minute to wake)
and lose local files on redeploy. Wake it before presenting.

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
