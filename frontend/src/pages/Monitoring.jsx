import { LineChart } from '../components/Charts.jsx'
import { Badge, Panel, SectionHeading } from '../components/Primitives.jsx'
import { ServiceTable } from './shared.jsx'

const COLORS = { db: '#28658a', api: '#2a8a7a', gateway: '#7a5aa6' }
const CHARTS = [
  { key: 'latency', title: 'Request latency', unit: ' ms', threshold: 300 },
  { key: 'memory', title: 'Memory (resident)', unit: ' MB', threshold: 150 },
  { key: 'cpu', title: 'CPU utilisation', unit: '%', threshold: 70 },
  { key: 'errors', title: 'Error rate', unit: '%', threshold: 5 },
]

export default function Monitoring({ data }) {
  const { history, services } = data
  const names = Object.keys(history.series)
  const bands = history.incidents.map((i) => ({ id: i.id, start: i.start, end: i.end, severity: i.severity }))
  const responding = services.filter((s) => s.seen !== 'no response').length
  return <>
    <SectionHeading eyebrow="OBSERVABILITY / LIVE SIGNALS" title="Monitoring" description="Live time series per service. Shaded bands mark incidents; dashed lines are alert reference levels."
      action={<span className="refresh-indicator"><span className="status-live" />Live · {history.intervalSeconds}s samples</span>} />
    <div className="chart-grid-2">{CHARTS.map((c) => <Panel key={c.key} title={c.title} subtitle="Last ~90 samples">
      <LineChart title={c.title} unit={c.unit} threshold={c.threshold} bands={bands}
        series={names.map((n) => ({ key: n, label: n, color: COLORS[n] || '#64717e', points: history.series[n].map((p) => ({ t: p.t, v: p[c.key] })) }))} />
    </Panel>)}</div>
    <Panel title="Service health" subtitle="Resource use, request performance and error rate"><ServiceTable services={services} /></Panel>
    <Panel title="Collection status" subtitle="Signal coverage for the monitored environment" className="spaced-panel">
      <div className="collection-grid">
        <div className="collection-item"><div className="collection-title"><strong>Service metrics</strong><Badge tone={responding === services.length ? 'good' : 'warning'}>{responding === services.length ? 'Receiving' : 'Partial'}</Badge></div><span>{responding} / {services.length} services responding</span></div>
        <div className="collection-item"><div className="collection-title"><strong>Application logs</strong><Badge tone="good">Receiving</Badge></div><span>{services.length} / {services.length} services, read on investigation</span></div>
        <div className="collection-item"><div className="collection-title"><strong>Distributed traces</strong><Badge tone="neutral">Not connected</Badge></div><span>No trace data available</span></div>
      </div>
    </Panel>
  </>
}
