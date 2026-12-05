import { useState } from 'react'
import { LineChart } from '../components/Charts.jsx'
import { Badge, EmptyState, Panel, ProgressBar, SectionHeading } from '../components/Primitives.jsx'
import { toneOf } from './shared.jsx'

const LIMITS = { memory: { key: 'memory', unit: ' MB', threshold: 150 }, latency: { key: 'latency', unit: ' ms', threshold: 300 } }

/** Fit a straight line to the last 20 samples and extend it 40 samples ahead. */
function projection(points, ahead = 40) {
  const w = points.slice(-20)
  if (w.length < 3) return []
  const n = w.length, mx = w.reduce((a, p) => a + p.t, 0) / n, my = w.reduce((a, p) => a + p.v, 0) / n
  const sxx = w.reduce((a, p) => a + (p.t - mx) ** 2, 0) || 1
  const slope = w.reduce((a, p) => a + (p.t - mx) * (p.v - my), 0) / sxx
  const last = w[n - 1], step = (last.t - w[0].t) / (n - 1) || 1000
  return Array.from({ length: ahead + 1 }, (_, i) => ({ t: last.t + i * step, v: Math.max(0, last.v + slope * i * step) }))
}

function Forecast({ prediction, history }) {
  const lim = prediction.metric.toLowerCase().includes('mem') ? LIMITS.memory : LIMITS.latency
  const raw = (history.series[prediction.service] || []).map((p) => ({ t: p.t, v: p[lim.key] })).slice(-60)
  const proj = projection(raw)
  if (!raw.length) return null
  return <div className="forecast-wrap"><LineChart title={`${prediction.service} ${lim.key} forecast`} unit={lim.unit} threshold={lim.threshold}
    series={[{ key: 'actual', label: 'Actual', color: '#2f7fb5', points: raw }, { key: 'proj', label: 'Projected (trend)', color: '#c08a2c', points: proj }]} /></div>
}

export default function Predictions({ data }) {
  const { predictions, health, history } = data
  const [open, setOpen] = useState({})
  return <>
    <SectionHeading eyebrow="INTELLIGENCE / FORECAST" title="Predictive AI" description="Risk estimates from recent metric trends. These are uncertain forecasts, not guarantees." action={<Badge tone="neutral">Trend model · live</Badge>} />
    <div className="callout callout-blue"><strong>How to read these estimates</strong><p>Risk is the estimated chance a metric reaches its threshold within the time range shown. Each estimate lists its evidence and the fit quality of the trend.</p></div>
    {health.learning || !predictions.length
      ? <Panel title="Forecasts"><EmptyState title="Collecting history" detail="Forecasts appear once enough recent samples are available." /></Panel>
      : <div className="prediction-list">{predictions.map((p) => <article className="prediction-card" key={`${p.service}-${p.metric}`}>
        <div className="prediction-main">
          <div className="prediction-title"><div><div className="service-name">{p.service}</div><div className="prediction-metric">Risk of elevated {p.metric.toLowerCase()}</div></div><Badge tone={toneOf(p.risk)}>{p.risk} risk</Badge></div>
          <div className="risk-meter"><div className="risk-meter-head"><span>Estimated risk</span><strong>{p.likelihood}%</strong></div><ProgressBar value={p.likelihood} tone={p.risk.toLowerCase()} /></div>
          <div className="prediction-evidence"><span className="evidence-label">Supporting evidence</span><p>{p.evidence}</p></div>
          <button className="text-button" aria-expanded={Boolean(open[`${p.service}-${p.metric}`])} onClick={() => setOpen({ ...open, [`${p.service}-${p.metric}`]: !open[`${p.service}-${p.metric}`] })}>{open[`${p.service}-${p.metric}`] ? 'Hide forecast chart' : 'Show forecast chart'}</button>
          {open[`${p.service}-${p.metric}`] && <Forecast prediction={p} history={history} />}
        </div>
        <div className="prediction-meta"><div><span className="method-label">Time horizon</span><strong>{p.horizon}</strong></div><div><span className="method-label">Trend fit</span><strong>{Math.round(p.confidence * 100)}%</strong></div><p>Estimate is uncertain and may change as new signals arrive.</p></div>
      </article>)}</div>}
    <Panel title="Forecast method" subtitle="Current model and known limits" className="spaced-panel"><div className="method-grid">
      <div><span className="method-label">Approach</span><strong>Linear trend projection</strong></div>
      <div><span className="method-label">Signals</span><strong>Memory and latency per service</strong></div>
      <div><span className="method-label">Window</span><strong>Last 20 samples</strong></div>
      <div><span className="method-label">Caveat</span><strong>Forecasts can miss sudden changes</strong></div></div></Panel>
  </>
}
