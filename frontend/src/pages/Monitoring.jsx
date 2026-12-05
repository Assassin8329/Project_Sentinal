import { useState } from 'react'
import { LineChart } from '../components/Charts.jsx'
import { Badge, Panel, SectionHeading } from '../components/Primitives.jsx'
import { ServiceTable } from './shared.jsx'

const COLORS = { db: '#2f7fb5', api: '#1fa38a', gateway: '#8a63c9', auth: '#d9822b', cache: '#d4558a' }
const CHARTS = [
  { key: 'latency', title: 'Request latency', unit: ' ms', threshold: 300 },
  { key: 'memory', title: 'Memory (resident)', unit: ' MB', threshold: 150 },
  { key: 'cpu', title: 'CPU utilisation', unit: '%', threshold: 70 },
  { key: 'errors', title: 'Error rate', unit: '%', threshold: 5 },
  { key: 'rps', title: 'Request rate (traffic)', unit: ' rps' },
]

const smooth = (pts, n = 6) => pts.map((p, i) => { const w = pts.slice(Math.max(0, i - n + 1), i + 1); return { ...p, v: w.reduce((a, q) => a + q.v, 0) / w.length } })

export default function Monitoring({ data }) {
  const { history, services } = data
  const allNames = Object.keys(history.series)
  const [range, setRange] = useState(90)
  const [hidden, setHidden] = useState([])
  const [frozen, setFrozen] = useState(null)
  const src = frozen || history
  const names = allNames.filter((n) => !hidden.includes(n))
  const toggle = (n) => setHidden((h) => (h.includes(n) ? h.filter((x) => x !== n) : [...h, n]))
  const secs = (n) => { const t = n * history.intervalSeconds; return t >= 60 ? `${Math.round(t / 60)} min` : `${t} s` }
  const bands = src.incidents.map((i) => ({ id: i.id, start: i.start, end: i.end, severity: i.severity }))
  const responding = services.filter((s) => s.seen !== 'no response').length
  return <>
    <SectionHeading eyebrow="OBSERVABILITY / LIVE SIGNALS" title="Monitoring" description="Live time series per service. Shaded bands mark incidents; dashed lines are alert reference levels."
      action={<span className="refresh-indicator"><span className="status-live" />Live · {history.intervalSeconds}s samples</span>} />
    <div className="chart-toolbar" role="toolbar" aria-label="Chart controls">
      <div className="chip-group" role="group" aria-label="Time range">{[30, 60, 90].map((n) => <button key={n} className={`chip ${range === n ? 'chip-on' : ''}`} aria-pressed={range === n} onClick={() => setRange(n)}>Last {secs(n)}</button>)}</div>
      <div className="chip-group" role="group" aria-label="Services">{allNames.map((n) => <button key={n} className={`chip ${hidden.includes(n) ? '' : 'chip-on'}`} aria-pressed={!hidden.includes(n)} onClick={() => toggle(n)}><i style={{ background: COLORS[n] || '#64717e' }} />{n}</button>)}</div>
      <button className="chip" onClick={() => setFrozen(frozen ? null : history)}>{frozen ? 'Resume live' : 'Freeze charts'}</button>
    </div>
    <div className="chart-grid-2">{CHARTS.map((c) => <Panel key={c.key} title={c.title} subtitle={c.key === 'rps' ? `Last ${secs(range)}, 6-sample moving average` : `Last ${secs(range)}`}>
      <LineChart title={c.title} unit={c.unit} threshold={c.threshold} bands={bands}
        series={names.map((n) => ({ key: n, label: n, color: COLORS[n] || '#64717e', points: (c.key === 'rps' ? smooth : (x) => x)(src.series[n].slice(-range).map((p) => ({ t: p.t, v: p[c.key] }))) }))} />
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
