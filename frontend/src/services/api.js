const API_BASE = import.meta.env.VITE_API_BASE_URL ?? ''
const USE_SAMPLE_DATA = import.meta.env.VITE_USE_SAMPLE_DATA === 'true'

const sample = {
  overview: {
    services: 12,
    healthy: 10,
    warning: 1,
    critical: 1,
    openIncidents: 3,
    metrics: [
      { name: 'CPU utilization', value: 42, unit: '%', change: '+3.2%', tone: 'normal', values: [32, 36, 34, 42, 39, 48, 44, 42] },
      { name: 'Memory usage', value: 68, unit: '%', change: '+8.1%', tone: 'warning', values: [52, 54, 56, 58, 61, 64, 66, 68] },
      { name: 'Request latency', value: 184, unit: 'ms', change: '-12 ms', tone: 'normal', values: [220, 213, 202, 199, 192, 189, 181, 184] },
      { name: 'Error rate', value: 0.8, unit: '%', change: '+0.2%', tone: 'warning', values: [0.4, 0.5, 0.4, 0.6, 0.6, 0.7, 0.8, 0.8] },
    ],
  },
  services: [
    { name: 'api-service', region: 'ap-south-1', cpu: 42, memory: 68, latency: 184, errors: 0.8, state: 'Warning', seen: '2 min ago' },
    { name: 'web-frontend', region: 'ap-south-1', cpu: 28, memory: 51, latency: 92, errors: 0.1, state: 'Healthy', seen: '1 min ago' },
    { name: 'auth-service', region: 'ap-south-1', cpu: 36, memory: 47, latency: 110, errors: 0.0, state: 'Healthy', seen: '1 min ago' },
    { name: 'jobs-worker', region: 'ap-south-1', cpu: 88, memory: 74, latency: 240, errors: 1.4, state: 'Critical', seen: '30 sec ago' },
  ],
  predictions: [
    { service: 'jobs-worker', metric: 'CPU utilization', risk: 'High', likelihood: 82, horizon: '15–30 min', evidence: 'CPU has risen 19 points over the last 20 minutes.', confidence: 0.78 },
    { service: 'api-service', metric: 'Memory usage', risk: 'Medium', likelihood: 61, horizon: '30–60 min', evidence: 'Memory is trending upward; no limit breach observed.', confidence: 0.69 },
    { service: 'web-frontend', metric: 'Request latency', risk: 'Low', likelihood: 24, horizon: '60+ min', evidence: 'Latency remains below the service threshold.', confidence: 0.84 },
  ],
  incidents: [
    { id: 'INC-2048', title: 'Worker CPU saturation', service: 'jobs-worker', severity: 'Critical', status: 'Investigating', opened: '2026-12-05T08:24:00Z', owner: 'On-call team' },
    { id: 'INC-2047', title: 'Elevated API memory trend', service: 'api-service', severity: 'Warning', status: 'Open', opened: '2026-12-05T08:11:00Z', owner: 'Unassigned' },
    { id: 'INC-2046', title: 'Intermittent upstream timeout', service: 'payments-api', severity: 'Warning', status: 'Monitoring', opened: '2026-12-05T07:52:00Z', owner: 'On-call team' },
    { id: 'INC-2041', title: 'Database pool recovered', service: 'data-store', severity: 'Info', status: 'Resolved', opened: '2026-12-05T06:15:00Z', owner: 'Shri' },
  ],
  analysis: {
    incident: 'INC-2048',
    summary: 'The worker service is using more CPU than its recent baseline. The available sample signals point to sustained queue processing as a possible contributor.',
    confidence: 0.72,
    hypotheses: [
      { title: 'Increased queue throughput', confidence: 0.72, evidence: 'Queue depth and worker CPU rose in the same time window.', source: 'queue_depth · last 20 min' },
      { title: 'Retry loop in a background task', confidence: 0.41, evidence: 'The error rate is elevated, but task-level logs are not connected yet.', source: 'application logs · sample only' },
      { title: 'Host resource contention', confidence: 0.26, evidence: 'Neighboring service signals are not available in this sample.', source: 'host metrics · unavailable' },
    ],
    timeline: [
      { time: '08:24 UTC', text: 'CPU anomaly detected', detail: 'Confidence 0.86 · above 80% baseline threshold' },
      { time: '08:22 UTC', text: 'Queue depth started rising', detail: 'Trend observed in the preceding 20 minute window' },
      { time: '08:18 UTC', text: 'Error rate crossed warning level', detail: '1.4% of requests · sample signal' },
    ],
  },
  actions: [
    { id: 'ACT-118', name: 'Restart api-service', service: 'api-service', risk: 'Medium', requestedBy: 'Prem', approvedBy: 'Pending', state: 'Awaiting approval', time: '08:29 UTC' },
    { id: 'ACT-117', name: 'Scale jobs-worker to 4 replicas', service: 'jobs-worker', risk: 'High', requestedBy: 'Shri', approvedBy: 'Rakesh', state: 'Verified', time: '07:56 UTC' },
    { id: 'ACT-116', name: 'Clear stale connection pool', service: 'data-store', risk: 'Low', requestedBy: 'Prem', approvedBy: 'Shri', state: 'Completed', time: '06:24 UTC' },
  ],
  reports: [
    { name: 'Service availability', value: '99.92%', note: 'Last 7 days', progress: 99.92 },
    { name: 'Mean time to detect', value: '4m 18s', note: 'Last 7 days · target under 5m', progress: 86 },
    { name: 'Mean time to recover', value: '22m 06s', note: 'Last 7 days · target under 30m', progress: 73 },
    { name: 'Alert precision', value: '87.4%', note: 'Last 30 days · sample evaluation', progress: 87.4 },
  ],
}

const TOKEN_KEY = 'sentora-token'
const authHeaders = () => { const t = sessionStorage.getItem(TOKEN_KEY); return t ? { 'X-Sentora-Token': t } : {} }
export const setAccessToken = (token) => sessionStorage.setItem(TOKEN_KEY, token)
export const hasAccessToken = () => Boolean(sessionStorage.getItem(TOKEN_KEY))

async function get(path, fallback) {
  if (USE_SAMPLE_DATA) return fallback
  const response = await fetch(`${API_BASE}/api/v1/${path}`, { headers: { Accept: 'application/json' } })
  if (!response.ok) throw new Error(`Request failed (${response.status})`)
  return response.json()
}

export class ApiError extends Error {
  constructor(message, status) { super(message); this.status = status }
}

async function post(path, body = {}) {
  if (USE_SAMPLE_DATA) throw new ApiError('Actions are disabled while showing sample data.', 0)
  const response = await fetch(`${API_BASE}/api/v1/${path}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json', ...authHeaders() },
    body: JSON.stringify(body),
  })
  const payload = await response.json().catch(() => ({}))
  if (!response.ok) throw new ApiError(payload.detail || `Request failed (${response.status})`, response.status)
  return payload
}

export const isUsingSampleData = USE_SAMPLE_DATA
export const getOverview = () => get('overview', sample.overview)
export const getServices = () => get('services', sample.services)
export const getPredictions = () => get('predictions', sample.predictions)
export const getIncidents = () => get('incidents', sample.incidents)
export const getAnalysis = (incident) => get(incident ? `analysis?incident=${encodeURIComponent(incident)}` : 'analysis', sample.analysis)
export const getActions = () => get('recovery/actions', sample.actions)
export const getReports = () => get('reports', sample.reports)
export const getHealth = () => get('health', { status: 'sample', learning: false, paused: false, ai_reasoner: 'sample', ai_enabled: false, token_required: false })
export const getHistory = (points = 90) => get(`metrics/history?points=${points}`, { series: {}, incidents: [], intervalSeconds: 1 })
export const getTopology = () => get('topology', { nodes: [] })
export const getIncidentDetail = (id) => get(`incidents/${encodeURIComponent(id)}`, null)
export const getScenarios = () => get('demo/scenarios', { scenarios: {}, services: [] })

export const decideAction = (id, approver, approve) => post(`recovery/actions/${id}/${approve ? 'approve' : 'reject'}`, { approver })
export const runScenario = (scenario, service) => post('demo/scenarios', { scenario, service })
export const resetDemo = () => post('demo/reset')
export const setPaused = (paused) => post(`control/${paused ? 'pause' : 'resume'}`)
export const auditUrl = (format = 'csv') => `${API_BASE}/api/v1/audit?format=${format}`
export const reportUrl = (id) => `${API_BASE}/api/v1/incidents/${encodeURIComponent(id)}/report`
export const getAiEvaluation = () => get('ai/evaluation', { available: false })
export const getCostInsights = () => get('insights/cost', { insights: [], disclaimer: 'Sample mode.', windowSamples: 0 })
