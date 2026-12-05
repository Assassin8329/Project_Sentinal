import { useState } from 'react'
import Lifecycle from '../components/Lifecycle.jsx'
import { Badge, Panel, SectionHeading } from '../components/Primitives.jsx'
import { statusLabel, toneOf } from './shared.jsx'

const DEFAULT_SERVICE = { bad_config: 'api', crash: 'db', bad_deploy: 'api', memory_leak: 'api', latency: 'gateway', cpu_spike: 'api', traffic_surge: 'db' }
const RISK_NOTE = { bad_config: 'Restart fails, then tries a rollback (needs approval)', crash: 'Needs human approval (db is stateful)', bad_deploy: 'Needs human approval (rollback)', memory_leak: 'Auto-recovers (low risk restart)', latency: 'Auto-recovers (low risk restart)', cpu_spike: 'Auto-recovers (low risk restart)', traffic_surge: 'Scales out capacity (needs approval on db)' }
const TITLES = { bad_config: 'Bad configuration (first fix fails)', crash: 'Service crash', bad_deploy: 'Bad deployment', memory_leak: 'Memory leak', latency: 'Slow responses', cpu_spike: 'CPU saturation', traffic_surge: 'Traffic surge (scale out)' }

export default function Lab({ data, onRun, onReset, onTogglePause, busy, onOpenIncident }) {
  const { scenarios, health, incidents } = data
  const [choice, setChoice] = useState({})
  const active = incidents.find((i) => !['Resolved', 'Escalated'].includes(i.status))
  return <>
    <SectionHeading eyebrow="DEMONSTRATION / CONTROLLED ENVIRONMENT" title="Failure Lab" description="Inject a real failure into the demo services and watch SENTORA detect, diagnose, recover and verify."
      action={<div className="lab-actions">
        <button className="button-secondary" disabled={busy} onClick={onTogglePause}>{health.paused ? 'Resume automation' : 'Pause automation'}</button>
        <button className="button-secondary" disabled={busy || health.learning} onClick={onReset}>Reset environment</button></div>} />
    <div className="callout callout-blue"><strong>Safe by design</strong><p>Failures are injected only into the three demo services started by SENTORA. Recovery uses an allow-list of actions, risk-based approval, a per-service circuit breaker and a pause switch. {health.paused && <strong>Automation is paused: no recovery action will run.</strong>}</p></div>
    {health.learning && <div className="callout callout-amber"><strong>Learning baseline</strong><p>SENTORA is learning normal behaviour. Failure injection unlocks in a few seconds.</p></div>}
    {active && <section className="live-incident" aria-label="Active incident"><div className="live-incident-head"><div><span className="eyebrow">ACTIVE INCIDENT · {active.id}</span><h2>{active.title}</h2></div>
      <div className="live-incident-actions"><Badge tone={toneOf(active.status)}>{statusLabel(active.status)}</Badge><button className="button-primary button-small" onClick={() => onOpenIncident(active.id)}>Open incident</button></div></div><Lifecycle status={active.status} /></section>}
    <div className="lab-grid">{Object.entries(scenarios.scenarios).map(([key, description]) => {
      const service = choice[key] || DEFAULT_SERVICE[key] || scenarios.services[0]
      return <article className="lab-card" key={key}>
        <h2>{TITLES[key] || key}</h2><p>{description}</p><span className="lab-note">{RISK_NOTE[key]}</span>
        <div className="lab-controls"><label><span className="sr-only">Target service</span>
          <select value={service} onChange={(e) => setChoice({ ...choice, [key]: e.target.value })}>{scenarios.services.map((s) => <option key={s} value={s}>{s}</option>)}</select></label>
          <button className="button-primary button-small" disabled={busy || health.learning || Boolean(active)} onClick={() => onRun(key, service)}>Inject failure</button></div>
      </article>
    })}</div>
    {active && <p className="lab-hint">Wait for the active incident to finish before injecting another failure.</p>}
    <Panel title="What to watch" subtitle="The sequence SENTORA follows each time" className="spaced-panel"><ol className="watch-list">
      <li><strong>Detect</strong> Statistical baselines flag the anomaly; related alerts are grouped into one incident.</li>
      <li><strong>Investigate</strong> Logs, metrics and the dependency graph are collected as evidence.</li>
      <li><strong>Diagnose</strong> The AI ({health.ai_reasoner}) ranks root causes with evidence and confidence.</li>
      <li><strong>Approve</strong> Low-risk fixes run automatically; others wait in Recovery for a human.</li>
      <li><strong>Recover and verify</strong> The action runs, then health must hold for 5 consecutive checks before the incident resolves.</li></ol></Panel>
  </>
}
