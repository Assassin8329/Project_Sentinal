import Icon from '../components/Icons.jsx'
import { Badge, Panel, SectionHeading, EmptyState } from '../components/Primitives.jsx'
import { IncidentList, SummaryCard, formatTime, statusLabel, toneOf } from './shared.jsx'

export default function Incidents({ data, useLocalTime, onOpenIncident }) {
  const { incidents } = data
  const active = incidents.filter((i) => !['Resolved', 'Escalated'].includes(i.status))
  const resolved = incidents.filter((i) => i.status === 'Resolved')
  const escalated = incidents.filter((i) => i.status === 'Escalated')
  return <>
    <SectionHeading eyebrow="OPERATIONS / EVENT MANAGEMENT" title="Incidents" description="Active and historical events. Related alerts are grouped into one incident."
      action={<button className="button-secondary" onClick={() => window.print()}>Export view</button>} />
    <div className="incident-stats">
      <SummaryCard label="Active" value={active.length} detail={active.length ? `${active.filter((i) => i.severity === 'Critical').length} critical` : 'None'} tone="red" />
      <SummaryCard label="Resolved" value={resolved.length} detail="Recovery verified by health checks" tone="green" />
      <SummaryCard label="Escalated" value={escalated.length} detail="Needed a human" tone="amber" />
    </div>
    <Panel title="Incident history" subtitle="Select an incident to open its investigation, timeline and recovery actions">
      {!incidents.length ? <EmptyState title="No incidents yet" detail="Inject a failure from the Failure Lab to see the full detect, diagnose, recover and verify loop." /> :
        <div className="table-scroll"><table>
          <caption className="sr-only">Active and historical incidents</caption>
          <thead><tr><th scope="col">Incident</th><th scope="col">Priority</th><th scope="col">Severity</th><th scope="col">Service</th><th scope="col">Status</th><th scope="col">Opened</th><th scope="col">Owner</th></tr></thead>
          <tbody>{incidents.map((i) => <tr key={i.id} className="row-clickable">
            <th scope="row"><button type="button" className="row-link" onClick={() => onOpenIncident(i.id)}><span className="incident-id">{i.id}</span><span className="incident-title">{i.title}</span></button></th>
            <td><Badge tone={i.priority === 'P1' ? 'critical' : i.priority === 'P2' ? 'warning' : 'neutral'}>{i.priority}</Badge></td><td><Badge tone={toneOf(i.severity)}>{i.severity}</Badge></td><td>{i.service}</td>
            <td><Badge tone={toneOf(i.status)}>{statusLabel(i.status)}</Badge></td>
            <td>{formatTime(i.opened, useLocalTime)}</td><td>{i.owner}</td>
          </tr>)}</tbody></table></div>}
    </Panel>
    <Panel title="Incident lifecycle" subtitle="Most recent first" className="spaced-panel"><IncidentList incidents={incidents.slice(0, 5)} onOpen={onOpenIncident} /></Panel>
  </>
}
