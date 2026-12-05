import { useEffect, useMemo, useState } from 'react'
import Icon from './components/Icons.jsx'
import { Badge, EmptyState, MetricCard, Panel, ProgressBar, SectionHeading } from './components/Primitives.jsx'
import {
  getActions, getAnalysis, getIncidents, getOverview, getPredictions, getReports,
  getServices, isUsingSampleData,
} from './services/api.js'

const navigation = [
  { id: 'overview', label: 'Overview', icon: 'overview' },
  { id: 'monitoring', label: 'Monitoring', icon: 'monitoring' },
  { id: 'predictions', label: 'Predictive AI', icon: 'prediction' },
  { id: 'incidents', label: 'Incidents', icon: 'incidents', count: 3 },
  { id: 'analysis', label: 'AI Analysis', icon: 'analysis' },
  { id: 'recovery', label: 'Recovery', icon: 'recovery' },
  { id: 'reports', label: 'Reports', icon: 'reports' },
]

const pageTitles = Object.fromEntries(navigation.map(({ id, label }) => [id, label]))
const dateFormatter = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

function App() {
  const [page, setPage] = useState('overview')
  const [theme, setTheme] = useState(() => localStorage.getItem('sentinel-theme') || 'light')
  const [useLocalTime, setUseLocalTime] = useState(false)
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [retryCount, setRetryCount] = useState(0)
  const [notice, setNotice] = useState('')

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('sentinel-theme', theme)
  }, [theme])

  useEffect(() => {
    let mounted = true
    Promise.all([getOverview(), getServices(), getPredictions(), getIncidents(), getAnalysis(), getActions(), getReports()])
      .then(([overview, services, predictions, incidents, analysis, actions, reports]) => {
        if (mounted) setData({ overview, services, predictions, incidents, analysis, actions, reports })
      })
      .catch((requestError) => { if (mounted) setError(requestError.message || 'Could not load dashboard data.') })
    return () => { mounted = false }
  }, [retryCount])

  const timeLabel = useMemo(() => useLocalTime ? 'Local time' : 'UTC', [useLocalTime])
  function showActionNotice(action, decision) {
    setNotice(`${decision} for ${action.name} recorded in this sample view. No action was executed.`)
    window.setTimeout(() => setNotice(''), 5000)
  }

  return <div className="app-shell">
    <a className="skip-link" href="#main-content">Skip to main content</a>
    <aside className="sidebar" aria-label="Main navigation">
      <div className="brand"><div className="brand-mark" aria-hidden="true">S</div><div><strong>Sentinel</strong><span>OPERATIONS</span></div></div>
      <div className="workspace-label">WORKSPACE</div>
      <nav className="nav-list">{navigation.map((item) => <button key={item.id} className={`nav-item ${page === item.id ? 'active' : ''}`} onClick={() => setPage(item.id)} aria-current={page === item.id ? 'page' : undefined}><Icon name={item.icon} /><span>{item.label}</span>{item.count && <span className="nav-count">{item.count}</span>}</button>)}</nav>
      <div className="sidebar-bottom"><div className="environment-card"><div className="environment-head"><span className="status-live" />Production</div><span>ap-south-1 · 12 services</span></div><div className="user-button"><span className="avatar">S</span><span className="user-meta"><strong>Subish</strong><small>Operations team</small></span></div></div>
    </aside>

    <div className="main-column">
      <header className="topbar"><div className="breadcrumb"><span>Workspace</span><Icon name="chevron" size={15} /><strong>{pageTitles[page]}</strong></div><div className="topbar-actions"><span className="system-state"><span className="status-live" />All systems operational</span><button className="time-toggle" onClick={() => setUseLocalTime(!useLocalTime)} aria-label={`Time display: ${timeLabel}. Toggle time zone`}><Icon name="clock" size={16} />{timeLabel}</button><button className="icon-button" onClick={() => setTheme(theme === 'light' ? 'dark' : 'light')} aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`}><Icon name={theme === 'light' ? 'moon' : 'sun'} /></button></div></header>
      <main id="main-content" className="main-content" tabIndex="-1">
        {isUsingSampleData && <div className="sample-banner"><span className="sample-label">SAMPLE DATA</span><span>Illustrative values are shown until the live API is connected.</span></div>}
        {notice && <div className="notice-banner" role="status">{notice}</div>}
        {!data && error ? <div className="load-error" role="alert"><strong>Dashboard data is unavailable</strong><p>{error}. Check the API connection, then try again.</p><button className="button-secondary" onClick={() => { setError(''); setRetryCount((count) => count + 1) }}>Try again</button></div> : !data ? <div className="loading-state" role="status">Loading operational data…</div> : <>
          {page === 'overview' && <Overview data={data} onNavigate={setPage} />}
          {page === 'monitoring' && <Monitoring data={data} />}
          {page === 'predictions' && <Predictions data={data} />}
          {page === 'incidents' && <Incidents data={data} useLocalTime={useLocalTime} />}
          {page === 'analysis' && <Analysis data={data} />}
          {page === 'recovery' && <Recovery data={data} onDecision={showActionNotice} />}
          {page === 'reports' && <Reports data={data} />}
        </>}
      </main>
      <footer className="footer"><span>Sentinel · Infrastructure operations</span><span>Sample environment <span className="footer-divider">·</span> Data refreshes when connected to the API</span></footer>
    </div>
  </div>
}

function Overview({ data, onNavigate }) {
  const { overview, incidents, services } = data
  return <>
    <SectionHeading eyebrow="OPERATIONS / OVERVIEW" title="Infrastructure health" description="A current view of service health, signals, and active incidents." action={<button className="button-secondary" onClick={() => onNavigate('incidents')}>View incidents <Icon name="arrow" size={15} /></button>} />
    <div className="summary-grid">
      <SummaryCard label="Services monitored" value={overview.services} detail="Across 2 regions" tone="blue" />
      <SummaryCard label="Healthy services" value={`${overview.healthy} / ${overview.services}`} detail="83% of monitored services" tone="green" />
      <SummaryCard label="Needs attention" value={overview.warning + overview.critical} detail={`${overview.critical} critical · ${overview.warning} warning`} tone="amber" />
      <SummaryCard label="Open incidents" value={overview.openIncidents} detail="1 requires investigation" tone="red" />
    </div>
    <Panel title="Key signals" subtitle="Latest sample values with recent trend" action={<button className="text-button" onClick={() => onNavigate('monitoring')}>Open monitoring <Icon name="arrow" size={14} /></button>}>
      <div className="metric-grid">{overview.metrics.map((metric) => <MetricCard key={metric.name} metric={metric} />)}</div>
    </Panel>
    <div className="two-column-layout overview-lower"><Panel title="Services requiring attention" subtitle="Sorted by current status" action={<button className="text-button" onClick={() => onNavigate('monitoring')}>All services <Icon name="arrow" size={14} /></button>}><ServiceTable services={services.filter((service) => service.state !== 'Healthy').slice(0, 3)} compact /></Panel><Panel title="Recent incidents" subtitle="Latest operational events" action={<button className="text-button" onClick={() => onNavigate('incidents')}>View all <Icon name="arrow" size={14} /></button>}><IncidentList incidents={incidents.slice(0, 3)} /></Panel></div>
  </>
}

function SummaryCard({ label, value, detail, tone }) {
  return <article className={`summary-card summary-${tone}`}><div className="summary-label">{label}<span className="summary-indicator" /></div><div className="summary-value">{value}</div><div className="summary-detail">{detail}</div></article>
}

function Monitoring({ data }) {
  return <><SectionHeading eyebrow="OBSERVABILITY / LIVE SIGNALS" title="Monitoring" description="Service-level metrics collected from the monitored environment." action={<span className="refresh-indicator"><span className="status-live" />Updated just now</span>} /><div className="metric-grid monitoring-metrics">{data.overview.metrics.map((metric) => <MetricCard key={metric.name} metric={metric} />)}</div><Panel title="Service health" subtitle="Resource use, request performance, and error rate"><ServiceTable services={data.services} /></Panel><Panel title="Collection status" subtitle="Signal coverage for the current environment" className="spaced-panel"><div className="collection-grid"><CollectionItem name="Prometheus metrics" state="Receiving" value="12 / 12 services" /><CollectionItem name="Application logs" state="Partial" value="8 / 12 services" /><CollectionItem name="OpenTelemetry traces" state="Not connected" value="No trace data available" /></div></Panel></>
}

function CollectionItem({ name, state, value }) {
  const tone = state === 'Receiving' ? 'good' : state === 'Partial' ? 'warning' : 'neutral'
  return <div className="collection-item"><div className="collection-title"><strong>{name}</strong><Badge tone={tone}>{state}</Badge></div><span>{value}</span></div>
}

function ServiceTable({ services, compact = false }) {
  if (!services.length) return <EmptyState title="No services to show" detail="Service data will appear when it is available from the monitoring API." />
  return <div className="table-scroll"><table><caption className="sr-only">Monitored services and current health signals</caption><thead><tr><th scope="col">Service</th><th scope="col">Status</th>{!compact && <th scope="col">Region</th>}<th scope="col">CPU</th><th scope="col">Memory</th><th scope="col">Latency</th><th scope="col">Errors</th>{!compact && <th scope="col">Last signal</th>}</tr></thead><tbody>{services.map((service) => <tr key={service.name}><th scope="row"><span className="service-name">{service.name}</span></th><td><Badge tone={service.state.toLowerCase()}>{service.state}</Badge></td>{!compact && <td>{service.region}</td>}<td>{service.cpu}%</td><td>{service.memory}%</td><td>{service.latency} ms</td><td>{service.errors}%</td>{!compact && <td className="text-muted">{service.seen}</td>}</tr>)}</tbody></table></div>
}

function Predictions({ data }) {
  return <><SectionHeading eyebrow="INTELLIGENCE / FORECAST" title="Predictive AI" description="Risk estimates from recent metric trends. These are uncertain forecasts, not guarantees." action={<Badge tone="neutral">Trend model · sample</Badge>} /><div className="callout callout-blue"><strong>How to read these estimates</strong><p>Risk shows the estimated chance of reaching a service threshold within the displayed time range. Each estimate includes the evidence and model confidence available for review.</p></div><div className="prediction-list">{data.predictions.map((prediction) => <PredictionCard key={`${prediction.service}-${prediction.metric}`} prediction={prediction} />)}</div><Panel title="Forecast method" subtitle="Current model and known limits"><div className="method-grid"><div><span className="method-label">Approach</span><strong>Linear trend projection</strong></div><div><span className="method-label">Signals</span><strong>CPU, memory, latency, errors</strong></div><div><span className="method-label">Refresh</span><strong>Every 5 minutes</strong></div><div><span className="method-label">Caveat</span><strong>Forecasts can miss sudden changes</strong></div></div></Panel></>
}

function PredictionCard({ prediction }) {
  return <article className="prediction-card"><div className="prediction-main"><div className="prediction-title"><div><div className="service-name">{prediction.service}</div><div className="prediction-metric">Risk of elevated {prediction.metric.toLowerCase()}</div></div><Badge tone={prediction.risk.toLowerCase()}>{prediction.risk} risk</Badge></div><div className="risk-meter"><div className="risk-meter-head"><span>Estimated risk</span><strong>{prediction.likelihood}%</strong></div><ProgressBar value={prediction.likelihood} tone={prediction.risk.toLowerCase()} /></div><div className="prediction-evidence"><span className="evidence-label">Supporting evidence</span><p>{prediction.evidence}</p></div></div><div className="prediction-meta"><div><span className="method-label">Time horizon</span><strong>{prediction.horizon}</strong></div><div><span className="method-label">Model confidence</span><strong>{Math.round(prediction.confidence * 100)}%</strong></div><p>Estimate is uncertain and may change as new signals arrive.</p></div></article>
}

function Incidents({ data, useLocalTime }) {
  return <><SectionHeading eyebrow="OPERATIONS / EVENT MANAGEMENT" title="Incidents" description="Active and historical events detected across monitored services." action={<button className="button-secondary" onClick={() => window.print()}>Export view</button>} /><div className="incident-stats"><SummaryCard label="Active" value="3" detail="Across 2 services" tone="red" /><SummaryCard label="Investigating" value="1" detail="Owned by on-call team" tone="amber" /><SummaryCard label="Resolved today" value="4" detail="Median recovery 18 min" tone="green" /></div><Panel title="Incident history" subtitle="Select an incident in a connected environment to open its investigation"><div className="table-scroll"><table><caption className="sr-only">Active and historical incidents</caption><thead><tr><th scope="col">Incident</th><th scope="col">Severity</th><th scope="col">Service</th><th scope="col">Status</th><th scope="col">Opened</th><th scope="col">Owner</th></tr></thead><tbody>{data.incidents.map((incident) => <tr key={incident.id}><th scope="row"><span className="incident-id">{incident.id}</span><span className="incident-title">{incident.title}</span></th><td><Badge tone={incident.severity.toLowerCase()}>{incident.severity}</Badge></td><td>{incident.service}</td><td>{incident.status}</td><td>{formatTime(incident.opened, useLocalTime)}</td><td>{incident.owner}</td></tr>)}</tbody></table></div></Panel><Panel title="Incident lifecycle" subtitle="Events shown in the order they were recorded" className="spaced-panel"><IncidentList incidents={data.incidents.slice(0, 3)} /></Panel></>
}

function formatTime(value, useLocalTime) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  if (!useLocalTime) return `${new Intl.DateTimeFormat('en-GB', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', timeZone: 'UTC', hour12: false }).format(date)} UTC`
  return dateFormatter.format(date)
}

function IncidentList({ incidents }) {
  return <div className="incident-list">{incidents.map((incident, index) => <div className="incident-list-row" key={incident.id}><div className={`incident-marker marker-${incident.severity.toLowerCase()}`} aria-hidden="true">{index + 1}</div><div className="incident-list-body"><div className="incident-list-title"><strong>{incident.title}</strong><Badge tone={incident.severity.toLowerCase()}>{incident.severity}</Badge></div><div className="incident-list-meta"><span>{incident.id}</span><span>{incident.service}</span><span>{incident.status}</span></div></div></div>)}</div>
}

function Analysis({ data }) {
  const analysis = data.analysis
  return <><SectionHeading eyebrow="INVESTIGATION / EVIDENCE REVIEW" title="AI Analysis" description={`Incident ${analysis.incident} · Evidence-based hypotheses for human review.`} action={<Badge tone="warning">Uncertain assessment</Badge>} /><div className="callout callout-amber"><strong>AI output is advisory</strong><p>Review the evidence and confidence before acting. The model may be incomplete or wrong; confirm findings with service telemetry and logs.</p></div><Panel title="Incident summary" subtitle="Generated from the current incident window"><p className="analysis-summary">{analysis.summary}</p><div className="analysis-confidence"><span>Overall confidence</span><div className="confidence-bar"><ProgressBar value={Math.round(analysis.confidence * 100)} tone="amber" /></div><strong>{Math.round(analysis.confidence * 100)}%</strong></div></Panel><div className="two-column-layout analysis-layout"><Panel title="Root cause hypotheses" subtitle="Ranked by current evidence"><div className="hypothesis-list">{analysis.hypotheses.map((hypothesis, index) => <article className="hypothesis" key={hypothesis.title}><div className="hypothesis-rank">0{index + 1}</div><div className="hypothesis-content"><div className="hypothesis-heading"><strong>{hypothesis.title}</strong><span>{Math.round(hypothesis.confidence * 100)}% confidence</span></div><p>{hypothesis.evidence}</p><div className="evidence-source">Evidence · {hypothesis.source}</div></div></article>)}</div></Panel><Panel title="Incident timeline" subtitle="Signals preceding detection"><div className="timeline">{analysis.timeline.map((event) => <div className="timeline-event" key={event.time}><span className="timeline-dot" /><time>{event.time}</time><div><strong>{event.text}</strong><p>{event.detail}</p></div></div>)}</div></Panel></div><Panel title="5 Whys review" subtitle="A structured path for the team to validate"><div className="why-list">{['Why did the worker CPU rise?', 'Why did queue processing increase?', 'Why did the queue grow?', 'Why did capacity not keep pace?', 'What evidence is still needed?'].map((question, index) => <div className="why-row" key={question}><span>0{index + 1}</span><strong>{question}</strong><span className="text-muted">Needs investigation</span></div>)}</div></Panel></>
}

function Recovery({ data, onDecision }) {
  return <><SectionHeading eyebrow="RESPONSE / HUMAN APPROVAL" title="Recovery" description="Review allowlisted recovery proposals and verify completed actions." action={<Badge tone="neutral">Approval required</Badge>} /><div className="callout callout-blue"><strong>Human approval gate</strong><p>Proposals do not run automatically. High-impact actions require approval from someone other than the requester. Approval is recorded for audit.</p></div><Panel title="Action requests" subtitle="Approvals and outcomes for the current environment"><div className="table-scroll"><table><caption className="sr-only">Recovery proposals, requests, approvals, and status</caption><thead><tr><th scope="col">Action</th><th scope="col">Risk</th><th scope="col">Requested by</th><th scope="col">Approved by</th><th scope="col">Status</th><th scope="col">Requested</th><th scope="col">Review</th></tr></thead><tbody>{data.actions.map((action) => <tr key={action.id}><th scope="row"><span className="service-name">{action.name}</span><span className="table-subline">{action.service} · {action.id}</span></th><td><Badge tone={action.risk.toLowerCase()}>{action.risk}</Badge></td><td>{action.requestedBy}</td><td>{action.approvedBy}</td><td>{action.state}</td><td>{action.time}</td><td>{action.state === 'Awaiting approval' ? <div className="review-actions"><button className="button-primary button-small" onClick={() => onDecision(action, 'Approval')} disabled={action.requestedBy === 'Subish'} aria-label={`Approve ${action.name}`}>Approve</button><button className="button-quiet button-small" onClick={() => onDecision(action, 'Rejection')}>Reject</button></div> : <span className="text-muted">—</span>}</td></tr>)}</tbody></table></div></Panel><Panel title="Verification checklist" subtitle="Confirm service health after an approved action" className="spaced-panel"><div className="verification-grid">{['Health endpoint returns ready', 'Error rate returned to baseline', 'Latency within service objective'].map((item) => <label className="verification-item" key={item}><input type="checkbox" /><span>{item}</span></label>)}</div><p className="verification-note">Sample actions are not connected to a live recovery engine. No infrastructure change is performed from this page.</p></Panel></>
}

function Reports({ data }) {
  return <><SectionHeading eyebrow="RELIABILITY / REPORTS" title="Reports" description="Service reliability and response indicators for the selected reporting window." action={<button className="button-secondary" onClick={() => window.print()}>Print report</button>} /><div className="report-period"><div><span className="method-label">REPORTING WINDOW</span><strong>Last 7 days</strong></div><div><span className="method-label">GENERATED</span><strong>05 Dec 2026 · 08:30 UTC</strong></div><Badge tone="neutral">Sample report</Badge></div><div className="report-grid">{data.reports.map((report) => <article className="report-card" key={report.name}><div className="report-name">{report.name}</div><strong className="report-value">{report.value}</strong><span className="report-note">{report.note}</span><ProgressBar value={report.progress} /></article>)}</div><div className="two-column-layout"><Panel title="Incident volume" subtitle="By severity · last 7 days"><div className="bar-chart" role="img" aria-label="Incident volume by day, sample data"><div className="chart-y-labels"><span>8</span><span>6</span><span>4</span><span>2</span><span>0</span></div><div className="bar-chart-plot">{[3, 5, 2, 7, 4, 3, 5].map((height, index) => <div className="bar-column" key={index}><div className="bar-stack"><span className="bar-critical" style={{ height: `${height * 8}%` }} /><span className="bar-warning" style={{ height: `${Math.max(7, (8 - height) * 4)}%` }} /></div><span className="bar-label">{['Sat', 'Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri'][index]}</span></div>)}</div></div><div className="chart-legend"><span><i className="legend-critical" />Critical</span><span><i className="legend-warning" />Warning</span></div></Panel><Panel title="Response performance" subtitle="Operational targets for this period"><div className="performance-list"><PerformanceItem label="Mean time to detect" value="4m 18s" target="5m target" percent={86} /><PerformanceItem label="Mean time to acknowledge" value="2m 40s" target="5m target" percent={54} /><PerformanceItem label="Mean time to recover" value="22m 06s" target="30m target" percent={73} /></div></Panel></div><p className="report-footnote">Report values are illustrative sample data. Connect the reporting API to display measured reliability results.</p></>
}

function PerformanceItem({ label, value, target, percent }) {
  return <div className="performance-item"><div className="performance-head"><span>{label}</span><strong>{value}</strong></div><div className="performance-sub"><span>{target}</span><span>{percent}% of target</span></div><ProgressBar value={percent} /></div>
}

export default App
