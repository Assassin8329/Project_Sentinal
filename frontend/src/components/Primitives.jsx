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
  const width = 160; const height = 42; const max = Math.max(...values); const min = Math.min(...values); const span = max - min || 1
  const points = values.map((value, index) => `${(index / (values.length - 1)) * width},${height - 5 - ((value - min) / span) * (height - 10)}`).join(' ')
  return <svg className={`sparkline spark-${tone}`} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}><polyline points={points} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg>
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
