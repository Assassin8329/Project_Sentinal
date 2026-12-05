import { useState } from 'react'
const BOX = { w: 150, h: 64, gap: 70 }
const tone = { Healthy: 'ok', Learning: 'idle', Warning: 'warn', Critical: 'crit' }

/** Request-flow map: clients -> gateway -> api -> db, coloured by live health. */
export default function DependencyMap({ nodes, services, incidents = [], onOpenIncident }) {
  const [picked, setPicked] = useState(null)
  if (!nodes.length) return <div className="chart-empty">Topology not available yet.</div>
  // Order so that a service sits to the left of whatever it depends on.
  const depth = {}
  const resolve = (name) => {
    if (depth[name] != null) return depth[name]
    const node = nodes.find((n) => n.name === name)
    depth[name] = node && node.dependsOn.length ? Math.max(...node.dependsOn.map(resolve)) + 1 : 0
    return depth[name]
  }
  nodes.forEach((n) => resolve(n.name))
  const maxDepth = Math.max(...Object.values(depth))
  const columns = Array.from({ length: maxDepth + 1 }, (_, d) => nodes.filter((n) => depth[n.name] === maxDepth - d))
  const pos = {}
  columns.forEach((col, ci) => col.forEach((n, ri) => { pos[n.name] = { x: 12 + ci * (BOX.w + BOX.gap), y: 14 + ri * (BOX.h + 16) } }))
  const width = 24 + columns.length * BOX.w + (columns.length - 1) * BOX.gap
  const height = 28 + Math.max(...columns.map((c) => c.length)) * (BOX.h + 16) - 16
  const byName = Object.fromEntries((services || []).map((s) => [s.name, s]))
  const label = nodes.map((n) => `${n.name} ${n.state}`).join(', ')

  const sel = picked && nodes.find((n) => n.name === picked)
  const selSvc = sel && byName[sel.name]
  const related = sel ? incidents.filter((i) => i.service === sel.name).slice(0, 3) : []
  const key = (e, n) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setPicked(picked === n ? null : n) } }
  return <>
  <svg className="depmap" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`Service dependency map. ${label}.`}>
    <defs><marker id="dm-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0 8 4 0 8z" className="depmap-arrow" /></marker></defs>
    {nodes.flatMap((n) => n.dependsOn.map((d) => {
      const a = pos[n.name]; const b = pos[d]
      const bad = n.state === 'Critical' || n.state === 'Warning' || nodes.find((q) => q.name === d)?.state !== 'Healthy'
      return <line key={`${n.name}-${d}`} className={`depmap-edge ${bad ? 'depmap-edge-bad' : ''}`} x1={a.x + BOX.w} y1={a.y + BOX.h / 2} x2={b.x - 2} y2={b.y + BOX.h / 2} markerEnd="url(#dm-arrow)" />
    }))}
    {nodes.flatMap((n) => n.dependsOn.map((d, i) => {
      const a = pos[n.name]; const b = pos[d]
      const bad = n.state === 'Critical' || n.state === 'Warning' || nodes.find((q) => q.name === d)?.state !== 'Healthy'
      const path = `M${a.x + BOX.w},${a.y + BOX.h / 2} L${b.x - 2},${b.y + BOX.h / 2}`
      return <circle key={`f-${n.name}-${d}`} className={`depmap-flow ${bad ? 'depmap-flow-bad' : ''}`} r="3">
        <animateMotion dur={bad ? '2.6s' : '1.4s'} begin={`${i * 0.4}s`} repeatCount="indefinite" path={path} /></circle>
    }))}
    {nodes.map((n) => {
      const p = pos[n.name]; const s = byName[n.name]
      return <g key={n.name} className={`depmap-node depmap-${tone[n.state] || 'idle'} ${picked === n.name ? 'depmap-selected' : ''}`} role="button" tabIndex="0" aria-pressed={picked === n.name} aria-label={`${n.name}, ${n.state}. Show details`} onClick={() => setPicked(picked === n.name ? null : n.name)} onKeyDown={(e) => key(e, n.name)} transform={`translate(${p.x},${p.y})`}>
        <rect width={BOX.w} height={BOX.h} rx="4" />
        <circle className="depmap-dot" cx="14" cy="16" r="4" />
        <text className="depmap-name" x="26" y="20">{n.name}</text>
        <text className="depmap-state" x={BOX.w - 10} y="20" textAnchor="end">{n.state}</text>
        <text className="depmap-meta" x="14" y="42">{s ? `${s.latency} ms · ${s.errors}% err` : 'no data'}</text>
        <text className="depmap-meta" x="14" y="56">{s ? `${s.memory}% mem · ${s.cpu}% cpu` : ''}</text>
      </g>
    })}
  </svg>
  {sel ? <div className="node-detail" role="region" aria-label={`${sel.name} details`}>
    <div className="node-detail-head"><strong>{sel.name} · {sel.state}</strong><button className="button-quiet button-small" onClick={() => setPicked(null)}>Close</button></div>
    {selSvc ? <div className="node-detail-grid">{[['Latency', `${selSvc.latency} ms`], ['Error rate', `${selSvc.errors}%`], ['CPU', `${selSvc.cpu}%`], ['Memory', `${selSvc.memory}%`], ['Region', selSvc.region]].map(([k, v]) => <div key={k}><span>{k}</span><strong>{v}</strong></div>)}</div> : <p>No metrics yet.</p>}
    <p>Depends on: {sel.dependsOn.length ? sel.dependsOn.join(', ') : 'nothing (leaf service)'} · Used by: {nodes.filter((q) => q.dependsOn.includes(sel.name)).map((q) => q.name).join(', ') || 'clients'}</p>
    {related.length > 0 && <p>Recent incidents: {related.map((i) => <button key={i.id} className="text-button" onClick={() => onOpenIncident?.(i.id)}>{i.id}</button>)}</p>}
  </div> : <p className="depmap-hint text-muted">Select a service to see its metrics, dependencies and incidents.</p>}
  </>
}
