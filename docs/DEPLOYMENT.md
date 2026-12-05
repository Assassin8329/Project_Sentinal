# Cloud Deployment

The whole system (API, engine, dashboard and the monitored demo services) ships as
**one container**, defined in `Dockerfile`.

## Render (free tier)

1. Push this repo to GitHub.
2. In Render: New > Blueprint, pick the repo. `render.yaml` configures the service.
3. Set `ANTHROPIC_API_KEY` (optional, enables Claude for diagnosis).
4. After deploy, open the service URL for the dashboard. Health: `/api/v1/health`.

`SENTORA_API_TOKEN` is generated automatically. It protects the approve/reject,
pause and failure-injection endpoints; send it as the `X-Sentora-Token` header.

## Run the container locally

```bash
docker build -t sentora .
docker run -p 8000:8000 -e SENTORA_API_TOKEN=demo sentora
```

## Architecture, reliability and cost notes

- **Single small container:** the services are lightweight (about 70 MB each), so the
  free tier is enough. No managed database is used; incident history is SQLite.
- **Reliability:** the engine loop survives errors in any one tick; the AI layer is
  optional (rule fallback); a container health check restarts a hung API.
- **Scaling path:** the `Backend` interface (`sentora/runtime/backend.py`) is the seam
  for a Docker/Kubernetes backend, and the store can move to Postgres.
- **Limits:** free-tier instances sleep when idle and the SQLite file is not persistent
  there, so incident history resets on redeploy.
