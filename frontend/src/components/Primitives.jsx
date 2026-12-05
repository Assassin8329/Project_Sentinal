import Icon from './Icons.jsx'

export function Badge({ children, tone = 'neutral' }) {
  return <span className={`badge badge-${tone}`}><span className="badge-dot" />{children}</span>
}

export function SectionHeading({ eyebrow, title, description, action }) {
  return <div className="section-heading"><div>{eyebrow && <div className="eyebrow">{eyebrow}</div>}<h1>{title}</h1>{description && <p>{description}</p>}</div>{action}</div>
}

export function Panel({ title, subtitle, action, children, className = '' }) {
  return <section className={`panel ${className}`}><div className="panel-head"><div><h2>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>{action}</div>{children}</section>
}

export function Sparkline({ values, tone = 'blue', label }) {
  const width = 112, height = 34, pad = 3
  const nums = (values && values.length ? values : [0, 0]).map(Number)
  const lo = Math.min(...nums), hi = Math.max(...nums), span = hi - lo || 1
  const pts = nums.map((v, i) => [pad + (i / Math.max(1, nums.length - 1)) * (width - 2 * pad), height - pad - ((v - lo) / span) * (height - 2 * pad)])
  const line = pts.map(([px, py]) => `${px.toFixed(1)},${py.toFixed(1)}`).join(' ')
  const last = pts[pts.length - 1]
  return <svg className={`sparkline spark-${tone}`} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
    <polygon points={`${pts[0][0]},${height} ${line} ${last[0]},${height}`} fill="currentColor" opacity="0.12" />
    <polyline points={line} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
    <circle cx={last[0]} cy={last[1]} r="2.6" fill="currentColor" stroke="var(--surface)" strokeWidth="1.5" /></svg>
}

export function MetricCard({ metric }) {
  return <article className="metric-card"><div className="metric-top"><span>{metric.name}</span><Badge tone={metric.tone}>{metric.tone === 'normal' ? 'Normal' : 'Elevated'}</Badge></div><div className="metric-value">{metric.value}<span>{metric.unit}</span></div><div className="metric-bottom"><span className={metric.change.startsWith('+') ? 'text-warning' : 'text-muted'}>{metric.change} <span className="text-muted">vs previous hour</span></span><Sparkline values={metric.values} tone={metric.tone === 'normal' ? 'blue' : 'amber'} label={`${metric.name} trend`} /></div></article>
}

export function EmptyState({ title, detail }) {
  return <div className="empty-state"><div className="empty-icon"><Icon name="analysis" size={22} /></div><strong>{title}</strong><p>{detail}</p></div>
}

export function ProgressBar({ value, tone = 'blue' }) {
  return <div className="progress-track" role="img" aria-label={`${value}%`}><div className={`progress-fill progress-${tone}`} style={{ width: `${Math.min(100, value)}%` }} /></div>
}
