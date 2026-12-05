import Icon from '../components/Icons.jsx'
import DependencyMap from '../components/DependencyMap.jsx'
import Lifecycle from '../components/Lifecycle.jsx'
import { Badge, MetricCard, Panel, SectionHeading } from '../components/Primitives.jsx'
import { IncidentList, ServiceTable, SummaryCard, statusLabel, toneOf } from './shared.jsx'

export default function Overview({ data, onNavigate, onOpenIncident }) {
  const { overview, incidents, services, topology, health } = data
  const active = incidents.find((i) => !['Resolved', 'Escalated'].includes(i.status))
  const pct = overview.services ? Math.round((overview.healthy / overview.services) * 100) : 0
  return <>
    <SectionHeading eyebrow="OPERATIONS / OVERVIEW" title="Infrastructure health" description="Live service health, dependencies and active incidents."
      action={<button className="button-secondary" onClick={() => onNavigate('lab')}>Open Failure Lab <Icon name="arrow" size={15} /></button>} />
    {health.learning && <div className="callout"><strong>Learning normal behaviour</strong><p>SENTORA is building a baseline from live telemetry. Anomaly detection arms itself in a few seconds.</p></div>}
    {active && <section className="live-incident" aria-label="Active incident">
      <div className="live-incident-head"><div><span className="eyebrow">ACTIVE INCIDENT · {active.id}</span><h2>{active.title}</h2></div>
        <div className="live-incident-actions"><Badge tone={toneOf(active.severity)}>{active.severity}</Badge><button className="button-primary button-small" onClick={() => onOpenIncident(active.id)}>Open incident</button></div></div>
      <Lifecycle status={active.status} />
      <p className="live-incident-note">Status: {statusLabel(active.status)}. {active.status === 'Awaiting approval' ? 'A human decision is needed in Recovery.' : 'SENTORA is handling this incident.'}</p>
    </section>}
    <div className="summary-grid">
      <SummaryCard label="Services monitored" value={overview.services} detail={data.services.map((s) => s.name).join(", ")} tone="blue" />
      <SummaryCard label="Healthy services" value={`${overview.healthy} / ${overview.services}`} detail={`${pct}% of monitored services`} tone="green" />
      <SummaryCard label="Needs attention" value={overview.warning + overview.critical} detail={`${overview.critical} critical · ${overview.warning} warning`} tone="amber" />
      <SummaryCard label="Open incidents" value={overview.openIncidents} detail={overview.openIncidents ? 'Being handled' : 'None right now'} tone="red" />
    </div>
    <Panel title="Service dependency map" subtitle="Request flow, coloured by live health. A failure propagates left from its root cause.">
      <div className="depmap-wrap"><DependencyMap nodes={topology.nodes} services={services} incidents={incidents} onOpenIncident={onOpenIncident} /></div>
    </Panel>
    <Panel title="Key signals" subtitle="Average across services, latest samples" action={<button className="text-button" onClick={() => onNavigate('monitoring')}>Open monitoring <Icon name="arrow" size={14} /></button>}>
      <div className="metric-grid">{overview.metrics.map((m) => <MetricCard key={m.name} metric={m} />)}</div>
    </Panel>
    <div className="two-column-layout overview-lower">
      <Panel title="Services requiring attention" subtitle="Anything not healthy right now" action={<button className="text-button" onClick={() => onNavigate('monitoring')}>All services <Icon name="arrow" size={14} /></button>}>
        <ServiceTable services={services.filter((s) => s.state !== 'Healthy' && s.state !== 'Learning')} compact emptyTitle="All services healthy" emptyDetail="Nothing needs attention right now." />
      </Panel>
      <Panel title="Recent incidents" subtitle="Select one to open its investigation" action={<button className="text-button" onClick={() => onNavigate('incidents')}>View all <Icon name="arrow" size={14} /></button>}>
        <IncidentList incidents={incidents.slice(0, 4)} onOpen={onOpenIncident} />
      </Panel>
    </div>
  </>
}
