import { Badge, EmptyState, Panel, SectionHeading } from '../components/Primitives.jsx'
import Lifecycle from '../components/Lifecycle.jsx'
import { toneOf } from './shared.jsx'

export default function Recovery({ data, operator, onDecide, busy, onOpenIncident }) {
  const { actions, incidents, health } = data
  const pending = actions.filter((a) => a.state === 'Awaiting approval')
  const live = incidents.filter((i) => !['Resolved', 'Escalated'].includes(i.status))
  return <>
    <SectionHeading eyebrow="RESPONSE / HUMAN APPROVAL" title="Recovery" description="Review allow-listed recovery proposals, approve or reject them, and watch verification."
      action={<Badge tone={health.paused ? 'critical' : pending.length ? 'warning' : 'good'}>{health.paused ? 'Automation paused' : pending.length ? `${pending.length} awaiting approval` : 'Approval gate active'}</Badge>} />
    <div className="callout callout-blue"><strong>Human approval gate</strong><p>Low-risk actions run automatically under policy. Medium and high-risk actions wait here. Approval must come from someone other than the requester, and every decision is recorded for audit. You are acting as <strong>{operator}</strong>.</p></div>
    {live.length > 0 && <Panel title="Recovery in progress" subtitle="Live status of each active incident">{live.map((i) => <div className="recovery-live" key={i.id}>
      <div className="recovery-live-head"><button className="text-button" onClick={() => onOpenIncident(i.id)}>{i.id} · {i.title}</button></div><Lifecycle status={i.status} /></div>)}</Panel>}
    <Panel title="Action requests" subtitle="Approvals and outcomes for the monitored environment" className="spaced-panel">
      {!actions.length ? <EmptyState title="No recovery actions yet" detail="Actions appear here when SENTORA proposes a fix for a detected incident." /> :
        <div className="table-scroll"><table>
          <caption className="sr-only">Recovery proposals, requests, approvals, and status</caption>
          <thead><tr><th scope="col">Action</th><th scope="col">Risk</th><th scope="col">Requested by</th><th scope="col">Approved by</th><th scope="col">Status</th><th scope="col">Requested</th><th scope="col">Review</th></tr></thead>
          <tbody>{actions.map((a) => <tr key={a.id}>
            <th scope="row" className="action-cell"><span className="service-name">{a.name}</span><span className="table-subline">{a.service} · {a.id} · {a.incident}</span><span className="table-subline">{a.rationale}</span></th>
            <td><Badge tone={toneOf(a.risk)}>{a.risk}</Badge></td><td>{a.requestedBy}</td><td>{a.approvedBy}</td>
            <td><Badge tone={toneOf(a.state)}>{a.state}</Badge></td><td>{a.time}</td>
            <td>{a.state === 'Awaiting approval' ? <div className="review-actions">
              <button className="button-primary button-small" disabled={busy || a.requestedBy.toLowerCase() === operator.toLowerCase()} onClick={() => onDecide(a, true)} aria-label={`Approve ${a.name}`}>Approve</button>
              <button className="button-quiet button-small" disabled={busy} onClick={() => onDecide(a, false)} aria-label={`Reject ${a.name}`}>Reject</button></div> : <span className="text-muted">—</span>}</td>
          </tr>)}</tbody></table></div>}
    </Panel>
    <Panel title="How recovery is verified" subtitle="An action counts as successful only after live checks pass" className="spaced-panel">
      <div className="verification-grid">{['Health endpoint returns ready', 'Error rate returns to baseline', 'Latency back within normal range', 'Sustained for 5 consecutive checks'].map((t) => <div className="verification-item" key={t}><span className="check-mark" aria-hidden="true" /><span>{t}</span></div>)}</div>
      <p className="verification-note">If verification times out, SENTORA tries the next strategy; when none are left it escalates to a human. Actions only ever run against the demo environment owned by this project.</p>
    </Panel>
  </>
}
