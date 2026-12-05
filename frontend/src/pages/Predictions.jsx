import { Badge, EmptyState, Panel, ProgressBar, SectionHeading } from '../components/Primitives.jsx'
import { toneOf } from './shared.jsx'

export default function Predictions({ data }) {
  const { predictions, health } = data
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
