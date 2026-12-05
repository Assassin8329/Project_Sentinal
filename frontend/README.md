# Sentinel frontend

React and Tailwind dashboard scaffold for the seven Sentinel operations pages.
The current view uses clearly marked sample data; no recovery action is sent to
infrastructure from this UI.

## Run locally

Install Node.js 20.19 or newer, then run these commands from `frontend/`:

```sh
npm install
npm run dev
```

For a production bundle, run `npm run build`. Copy `.env.example` to `.env.local`
to configure the API base URL and sample-data mode. Sample mode is on by default.
Set `VITE_USE_SAMPLE_DATA=false` when the backend endpoints are available under
`/api/v1/`.

## API endpoints used

- `GET /api/v1/overview`
- `GET /api/v1/services`
- `GET /api/v1/predictions`
- `GET /api/v1/incidents`
- `GET /api/v1/analysis`
- `GET /api/v1/recovery/actions`
- `GET /api/v1/reports`

The response shapes currently match the sample objects in `src/services/api.js`.
