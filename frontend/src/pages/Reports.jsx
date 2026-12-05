import { useEffect, useState } from 'react'

import { Badge, Panel, ProgressBar, SectionHeading } from '../components/Primitives.jsx'

import { auditUrl, getCostInsights } from '../services/api.js'

import { duration, toneOf } from './shared.jsx'



export default function Reports({ data }) {

  const { reports, incidents, history } = data

  const [cost, setCost] = useState(null)

  useEffect(() => {

    const load = () => getCostInsights().then(setCost).catch(() => {})

    load()

    const t = window.setInterval(load, 10000)

    return () => window.clearInterval(t)

  }, [])

  const windows = Object.fromEntries(history.incidents.map((w) => [w.id, w]))

  const rows = incidents.map((i) => { const w = windows[i.id]; return { ...i, seconds: w ? ((w.end ?? Date.now()) - w.start) / 1000 : null, open: !w?.end } })

  const longest = Math.max(1, ...rows.map((r) => r.seconds || 0))

  return <>

    <SectionHeading eyebrow="RELIABILITY / REPORTS" title="Reports" description="Measured reliability and response indicators since monitoring started." action={<span className="header-actions"><a className="button-secondary" href={auditUrl('csv')} download>Export audit log (CSV)</a> <button className="button-secondary" onClick={() => window.print()}>Print report</button></span>} />

    <div className="report-period"><div><span className="method-label">REPORTING WINDOW</span><strong>Since monitoring started</strong></div><div><span className="method-label">GENERATED</span><strong>{new Date().toISOString().slice(0, 19).replace('T', ' ')} UTC</strong></div><Badge tone="good">Measured data</Badge></div>

    <div className="report-grid">{reports.map((r) => <article className="report-card" key={r.name}><div className="report-name">{r.name}</div><strong className="report-value">{r.value}</strong><span className="report-note">{r.note}</span><ProgressBar value={r.progress} /></article>)}</div>

    <Panel title="Incident recovery times" subtitle="Detection to verified recovery, one bar per incident">

      {!rows.length ? <p className="drawer-empty">No incidents recorded yet.</p> : <div className="duration-list">{rows.map((r) => <div className="duration-row" key={r.id}>

        <div className="duration-label"><strong>{r.id}</strong><span>{r.title}</span></div>

        <div className="duration-bar"><ProgressBar value={Math.round(((r.seconds || 0) / longest) * 100)} tone={r.status === 'Resolved' ? 'blue' : 'amber'} /></div>

        <div className="duration-value">{duration(r.seconds)} <Badge tone={toneOf(r.status)}>{r.status === 'Monitoring' ? 'Verifying' : r.status}</Badge></div></div>)}</div>}

    </Panel>

    <Panel title="Efficiency insights" subtitle="Where resources look wasted or at risk" className="spaced-panel">

      {!cost ? <p className="drawer-empty">Loading…</p> : !cost.insights.length ? <p className="drawer-empty">{cost.windowSamples < 60 ? 'Collecting usage data. Insights need about a minute of samples.' : 'No wasteful usage detected in the observed window.'}</p> :

        <ul className="action-list">{cost.insights.map((i, n) => <li key={`${i.service}-${n}`}><div><strong>{i.service}: {i.finding}</strong><span className="table-subline">{i.evidence}</span><span className="table-subline">{i.recommendation}</span></div></li>)}</ul>}

      <p className="verification-note">{cost?.disclaimer ?? 'Heuristic analysis of observed usage.'}</p>

    </Panel>

    <p className="report-footnote">All values are computed from live telemetry and the incident log. Nothing on this page is sample data.</p>

  </>

}

