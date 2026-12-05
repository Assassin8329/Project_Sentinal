import { useEffect, useRef } from 'react'
import Lifecycle from '../components/Lifecycle.jsx'
import { Badge, Panel } from '../components/Primitives.jsx'
import { reportUrl } from '../services/api.js'
import { duration, statusLabel, toneOf } from './shared.jsx'

export default function IncidentDrawer({ incident, onClose, operator, onDecide, busy }) {
  const ref = useRef(null)
  useEffect(() => {
    ref.current?.focus()
    const onKey = (e) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  const d = incident?.diagnosis
  const autoApproved = incident?.actions?.some((a) => (a.approvedBy || '').startsWith('policy'))
  return <div className="drawer-backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose() }}>
    <aside className="drawer" role="dialog" aria-modal="true" aria-label={incident ? `Incident ${incident.id}` : 'Incident'} tabIndex="-1" ref={ref}>
      <header className="drawer-head">
        <div><span className="eyebrow">INCIDENT {incident?.id}</span><h2>{incident?.title ?? 'Loading…'}</h2></div>
        <div className="drawer-head-actions">{incident && <a className="button-secondary button-small" href={reportUrl(incident.id)} download>Download report</a>}<button className="button-quiet button-small" onClick={onClose}>Close</button></div>
      </header>
      {!incident ? <p className="text-muted">Loading incident…</p> : <div className="drawer-body">
        <div className="drawer-meta">
          <Badge tone={incident.priority === 'P1' ? 'critical' : incident.priority === 'P2' ? 'warning' : 'neutral'}>{incident.priority}</Badge><Badge tone={toneOf(incident.severity)}>{incident.severity}</Badge><Badge tone={toneOf(incident.status)}>{statusLabel(incident.status)}</Badge>
          <span>{incident.impact}</span><span>Affected: {incident.affected.join(', ')}</span><span>Duration: {duration(incident.durationSeconds)}</span>
        </div>
        <Lifecycle status={incident.status} autoApproved={autoApproved} />
        {d && <Panel title="AI diagnosis" subtitle={`Reasoner: ${d.reasoner} · confidence ${Math.round(d.confidence * 100)}%`}>
          <p className="analysis-summary">{d.summary}</p>
          {d.notes?.length > 0 && <div className="callout callout-amber"><strong>Fallback used</strong><p>{d.notes.join(' ')}</p></div>}
          <div className="hypothesis-list">{d.hypotheses.map((h, i) => <article className="hypothesis" key={h.title}>
            <div className="hypothesis-rank">0{i + 1}</div><div className="hypothesis-content">
              <div className="hypothesis-heading"><strong>{h.title}</strong><span>{Math.round(h.confidence * 100)}% confidence</span></div>
              <p>{h.evidence}</p><div className="evidence-source">Evidence · {h.source}</div></div></article>)}</div>
        </Panel>}
        <Panel title="Recovery actions" subtitle="Proposed and executed for this incident">
          {!incident.actions.length ? <p className="drawer-empty">No action proposed yet.</p> : <ul className="action-list">{incident.actions.map((a) => <li key={a.id}>
            <div><strong>{a.name}</strong><span className="table-subline">{a.id} · requested by {a.requestedBy} · approved by {a.approvedBy}</span><span className="table-subline">{a.rationale}</span></div>
            <div className="action-side"><Badge tone={toneOf(a.risk)}>{a.risk} risk</Badge><Badge tone={toneOf(a.state)}>{a.state}</Badge>
              {a.state === 'Awaiting approval' && <div className="review-actions">
                <button className="button-primary button-small" disabled={busy || a.requestedBy.toLowerCase() === operator.toLowerCase()} onClick={() => onDecide(a, true)}>Approve</button>
                <button className="button-quiet button-small" disabled={busy} onClick={() => onDecide(a, false)}>Reject</button></div>}
            </div></li>)}</ul>}
        </Panel>
        <Panel title="Timeline" subtitle="Everything recorded for audit, newest first"><div className="timeline">{incident.timeline.map((e, i) => <div className="timeline-event" key={`${e.time}-${i}`}>
          <span className="timeline-dot" /><time>{e.time}</time><div><strong>{e.text}</strong>{e.actor && <span className="actor-tag">{e.actor}</span>}{e.detail && <p>{e.detail}</p>}</div></div>)}</div></Panel>
      </div>}
    </aside>
  </div>
}
