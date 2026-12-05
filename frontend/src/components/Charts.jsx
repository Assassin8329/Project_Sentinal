import { useMemo, useRef, useState } from 'react'

const W = 640
const H = 190
const PAD = { top: 10, right: 12, bottom: 22, left: 44 }

function niceMax(value) {
  if (value <= 0) return 1
  const exp = 10 ** Math.floor(Math.log10(value))
  const base = value / exp
  return (base <= 1 ? 1 : base <= 2 ? 2 : base <= 5 ? 5 : 10) * exp
}

const clock = (t) => new Date(t).toLocaleTimeString([], { hour12: false })

/**
 * Multi-series time chart with incident bands and a hover read-out.
 * series: [{ key, label, color, points: [{ t, v }] }]   bands: [{ start, end, severity }]
 */
export function LineChart({ title, unit = '', series, bands = [], threshold, formatValue = (v) => Math.round(v * 10) / 10 }) {
  const [hover, setHover] = useState(null)
  const ref = useRef(null)
  const all = series.flatMap((s) => s.points)
  const view = useMemo(() => {
    if (!all.length) return null
    const t0 = Math.min(...all.map((p) => p.t))
    const t1 = Math.max(...all.map((p) => p.t), t0 + 1)
    const peak = Math.max(...all.map((p) => p.v), threshold || 0)
    return { t0, t1, yMax: niceMax(peak * 1.1) }
  }, [all, threshold])

  if (!view) return <div className="chart-empty">Waiting for samples…</div>
  const x = (t) => PAD.left + ((t - view.t0) / (view.t1 - view.t0)) * (W - PAD.left - PAD.right)
  const y = (v) => PAD.top + (1 - v / view.yMax) * (H - PAD.top - PAD.bottom)
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => f * view.yMax)

  function onMove(event) {
    const box = ref.current.getBoundingClientRect()
    const px = ((event.clientX - box.left) / box.width) * W
    const t = view.t0 + ((px - PAD.left) / (W - PAD.left - PAD.right)) * (view.t1 - view.t0)
    const nearest = series[0]?.points.reduce((best, p) => (Math.abs(p.t - t) < Math.abs(best.t - t) ? p : best), series[0].points[0])
    setHover(nearest ? nearest.t : null)
  }
  const readout = hover == null ? [] : series.map((s) => {
    const p = s.points.reduce((best, q) => (Math.abs(q.t - hover) < Math.abs(best.t - hover) ? q : best), s.points[0])
    return { label: s.label, color: s.color, value: p ? p.v : null }
  })

  const summary = series.map((s) => `${s.label} now ${formatValue(s.points[s.points.length - 1]?.v ?? 0)}${unit}`).join(', ')
  return <figure className="chart">
    <div className="chart-wrap" onMouseMove={onMove} onMouseLeave={() => setHover(null)}>
      <svg ref={ref} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${title}. ${summary}.`}>
        {bands.map((b) => {
          const start = Math.max(b.start, view.t0)
          const end = Math.min(b.end ?? view.t1, view.t1)
          if (end <= view.t0 || start >= view.t1) return null
          return <rect key={`${b.id}-${b.start}`} className={`chart-band chart-band-${(b.severity || 'warning').toLowerCase()}`}
            x={x(start)} y={PAD.top} width={Math.max(2, x(end) - x(start))} height={H - PAD.top - PAD.bottom} />
        })}
        {ticks.map((tick) => <g key={tick}>
          <line className="chart-grid" x1={PAD.left} x2={W - PAD.right} y1={y(tick)} y2={y(tick)} />
          <text className="chart-axis" x={PAD.left - 6} y={y(tick) + 3} textAnchor="end">{formatValue(tick)}</text>
        </g>)}
        {threshold != null && <line className="chart-threshold" x1={PAD.left} x2={W - PAD.right} y1={y(threshold)} y2={y(threshold)} />}
        <text className="chart-axis" x={PAD.left} y={H - 6}>{clock(view.t0)}</text>
        <text className="chart-axis" x={W - PAD.right} y={H - 6} textAnchor="end">{clock(view.t1)}</text>
        {series.map((s) => <polyline key={s.key} fill="none" stroke={s.color} strokeWidth="1.8" strokeLinejoin="round" strokeLinecap="round"
          points={s.points.map((p) => `${x(p.t).toFixed(1)},${y(p.v).toFixed(1)}`).join(' ')} />)}
        {hover != null && <line className="chart-cursor" x1={x(hover)} x2={x(hover)} y1={PAD.top} y2={H - PAD.bottom} />}
      </svg>
      {hover != null && <div className="chart-tip" role="status"><strong>{clock(hover)}</strong>
        {readout.map((r) => <span key={r.label}><i style={{ background: r.color }} />{r.label}: {r.value == null ? '–' : `${formatValue(r.value)}${unit}`}</span>)}</div>}
    </div>
    <figcaption className="chart-legend">{series.map((s) => <span key={s.key}><i style={{ background: s.color }} />{s.label}</span>)}
      {bands.length > 0 && <span><i className="legend-band" />Incident window</span>}
      {threshold != null && <span><i className="legend-threshold" />Threshold</span>}</figcaption>
  </figure>
}
