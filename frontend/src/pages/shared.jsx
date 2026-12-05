import { Badge, EmptyState } from '../components/Primitives.jsx'

const dateFormatter = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'medium' })

export function formatTime(value, local) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return local ? dateFormatter.format(date) : `${date.toISOString().slice(11, 19)} UTC`
}

export function duration(seconds) {
  if (seconds == null) return '–'
  const m = Math.floor(seconds / 60)
  return m ? `${m}m ${String(Math.round(seconds % 60)).padStart(2, '0')}s` : `${Math.round(seconds)}s`
}

/** Badge tone for any status/severity/risk/state string. */
export function toneOf(value = '') {
  const v = value.toLowerCase()
  if (['critical', 'failed', 'blocked', 'escalated', 'high', 'rejected'].includes(v)) return 'critical'
  if (['warning', 'awaiting approval', 'medium', 'learning'].includes(v)) return 'warning'
  if (['resolved', 'verified', 'healthy', 'completed', 'low', 'approved'].includes(v)) return 'good'
  if (['investigating', 'recovering', 'monitoring', 'executing', 'verifying', 'open'].includes(v)) return 'investigating'
  return 'neutral'
}

export const statusLabel = (status) => (status === 'Monitoring' ? 'Verifying' : status)

export function SummaryCard({ label, value, detail, tone }) {
  return <article className={`summary-card summary-${tone}`}>
    <div className="summary-label">{label}<span className="summary-indicator" /></div>
    <div className="summary-value">{value}</div>
    <div className="summary-detail">{detail}</div>
  </article>
}

export function ServiceTable({ services, compact = false, emptyTitle = 'No services to show', emptyDetail = 'Service data will appear when it is available from the monitoring API.' }) {
  if (!services.length) return <EmptyState title={emptyTitle} detail={emptyDetail} />
  return <div className="table-scroll"><table>
    <caption className="sr-only">Monitored services and current health signals</caption>
    <thead><tr><th scope="col">Service</th><th scope="col">Status</th>{!compact && <th scope="col">Region</th>}<th scope="col">CPU</th><th scope="col">Memory</th><th scope="col">Latency</th><th scope="col">Errors</th>{!compact && <th scope="col">Last signal</th>}</tr></thead>
    <tbody>{services.map((s) => <tr key={s.name}>
      <th scope="row"><span className="service-name">{s.name}</span></th>
      <td><Badge tone={toneOf(s.state)}>{s.state}</Badge></td>
      {!compact && <td>{s.region}</td>}
      <td>{s.cpu}%</td><td>{s.memory}%</td><td>{s.latency} ms</td><td>{s.errors}%</td>
      {!compact && <td className="text-muted">{s.seen}</td>}
    </tr>)}</tbody>
  </table></div>
}

export function IncidentList({ incidents, onOpen }) {
  if (!incidents.length) return <EmptyState title="No incidents" detail="Nothing has been detected. Use the Failure Lab to inject a failure and watch SENTORA respond." />
  return <div className="incident-list">{incidents.map((incident, index) =>
    <button type="button" className="incident-list-row incident-list-button" key={incident.id} onClick={() => onOpen?.(incident.id)} aria-label={`Open ${incident.id}: ${incident.title}`}>
      <div className={`incident-marker marker-${incident.severity.toLowerCase()}`} aria-hidden="true">{index + 1}</div>
      <div className="incident-list-body">
        <div className="incident-list-title"><strong>{incident.title}</strong><Badge tone={toneOf(incident.severity)}>{incident.severity}</Badge></div>
        <div className="incident-list-meta"><span>{incident.id}</span><span>{incident.service}</span><span>{statusLabel(incident.status)}</span></div>
      </div>
    </button>)}</div>
}
