import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import Icon from './components/Icons.jsx'
import {
  ApiError, decideAction, getActions, getAnalysis, getHealth, getHistory, getIncidentDetail, getIncidents,
  getOverview, getPredictions, getReports, getScenarios, getServices, getTopology, isUsingSampleData,
  resetDemo, runScenario, setAccessToken, setPaused,
} from './services/api.js'
import Analysis from './pages/Analysis.jsx'
import IncidentDrawer from './pages/IncidentDrawer.jsx'
import Incidents from './pages/Incidents.jsx'
import Lab from './pages/Lab.jsx'
import Monitoring from './pages/Monitoring.jsx'
import Overview from './pages/Overview.jsx'
import Predictions from './pages/Predictions.jsx'
import Recovery from './pages/Recovery.jsx'
import Reports from './pages/Reports.jsx'

const navigation = [
  { id: 'overview', label: 'Overview', icon: 'overview' },
  { id: 'monitoring', label: 'Monitoring', icon: 'monitoring' },
  { id: 'predictions', label: 'Predictive AI', icon: 'prediction' },
  { id: 'incidents', label: 'Incidents', icon: 'incidents' },
  { id: 'analysis', label: 'AI Analysis', icon: 'analysis' },
  { id: 'recovery', label: 'Recovery', icon: 'recovery' },
  { id: 'lab', label: 'Failure Lab', icon: 'lab' },
  { id: 'reports', label: 'Reports', icon: 'reports' },
]
const pageTitles = Object.fromEntries(navigation.map(({ id, label }) => [id, label]))
const POLL_MS = 2000

async function loadAll() {
  const [overview, services, predictions, incidents, analysis, actions, reports, health, history, topology, scenarios] = await Promise.all([
    getOverview(), getServices(), getPredictions(), getIncidents(), getAnalysis(), getActions(), getReports(),
    getHealth(), getHistory(90), getTopology(), getScenarios(),
  ])
  return { overview, services, predictions, incidents, analysis, actions, reports, health, history, topology, scenarios }
}

function App() {
  const [page, setPage] = useState('overview')
  const [theme, setTheme] = useState(() => localStorage.getItem('sentinel-theme') || 'light')
  const [useLocalTime, setUseLocalTime] = useState(false)
  const [operator, setOperator] = useState(() => localStorage.getItem('sentora-operator') || 'Operator')
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [offline, setOffline] = useState(false)
  const [retryCount, setRetryCount] = useState(0)
  const [notice, setNotice] = useState(null)
  const [busy, setBusy] = useState(false)
  const [selectedId, setSelectedId] = useState(null)
  const [detail, setDetail] = useState(null)
  const noticeTimer = useRef(null)

  useEffect(() => { document.documentElement.dataset.theme = theme; localStorage.setItem('sentinel-theme', theme) }, [theme])
  useEffect(() => { localStorage.setItem('sentora-operator', operator) }, [operator])

  const refresh = useCallback(async () => {
    try {
      setData(await loadAll()); setError(''); setOffline(false)
    } catch (requestError) {
      setOffline(true)
      setError((current) => current || requestError.message || 'Could not load dashboard data.')
    }
  }, [])

  useEffect(() => {
    refresh()
    if (isUsingSampleData) return undefined
    const timer = window.setInterval(() => { if (!document.hidden) refresh() }, POLL_MS)
    return () => window.clearInterval(timer)
  }, [refresh, retryCount])

  useEffect(() => {
    if (!selectedId) { setDetail(null); return undefined }
    let live = true
    const load = () => getIncidentDetail(selectedId).then((d) => { if (live) setDetail(d) }).catch(() => {})
    load()
    const timer = window.setInterval(load, POLL_MS)
    return () => { live = false; window.clearInterval(timer) }
  }, [selectedId])

  function flash(message, tone = 'good') {
    window.clearTimeout(noticeTimer.current)
    setNotice({ message, tone })
    noticeTimer.current = window.setTimeout(() => setNotice(null), 6000)
  }

  /** Run a control call; if the server wants an access token, ask once and retry. */
  async function guarded(fn, success) {
    setBusy(true)
    try {
      try { await fn() } catch (err) {
        if (!(err instanceof ApiError) || err.status !== 401) throw err
        const token = window.prompt('This deployment requires an access token for control actions:')
        if (!token) throw new Error('An access token is required for this action.')
        setAccessToken(token)
        await fn()
      }
      if (success) flash(success)
      await refresh()
    } catch (err) {
      flash(err.message || 'The action failed.', 'bad')
    } finally { setBusy(false) }
  }

  const onDecide = (action, approve) => guarded(() => decideAction(action.id, operator, approve),
    `${approve ? 'Approval' : 'Rejection'} for "${action.name}" recorded as ${operator}.`)
  const onRun = (scenario, service) => guarded(() => runScenario(scenario, service), `Injected ${scenario.replace('_', ' ')} into ${service}. Watch the incident unfold.`)
  const onReset = () => guarded(() => resetDemo(), 'Demo environment reset to the stable release.')
  const onTogglePause = () => guarded(() => setPaused(!data.health.paused), data.health.paused ? 'Automation resumed.' : 'Automation paused. No recovery will run.')
  function renameOperator() {
    const name = window.prompt('Name recorded on approvals:', operator)
    if (name && name.trim()) setOperator(name.trim())
  }

  const timeLabel = useMemo(() => useLocalTime ? 'Local time' : 'UTC', [useLocalTime])
  const state = useMemo(() => {
    if (!data) return { text: 'Connecting…', tone: 'idle' }
    if (data.health.paused) return { text: 'Automation paused', tone: 'warn' }
    if (data.health.learning) return { text: 'Learning baseline', tone: 'idle' }
    if (data.overview.critical) return { text: 'Critical incident in progress', tone: 'crit' }
    if (data.overview.warning) return { text: 'Degraded · recovery in progress', tone: 'warn' }
    return { text: 'All systems operational', tone: 'ok' }
  }, [data])
  const openCount = data?.overview.openIncidents || 0

  return <div className="app-shell">
    <a className="skip-link" href="#main-content">Skip to main content</a>
    <aside className="sidebar" aria-label="Main navigation">
      <div className="brand"><div className="brand-mark" aria-hidden="true">S</div><div><strong>SENTORA</strong><span>SELF-HEALING OPS</span></div></div>
      <div className="workspace-label">WORKSPACE</div>
      <nav className="nav-list">{navigation.map((item) => <button key={item.id} className={`nav-item ${page === item.id ? 'active' : ''}`} onClick={() => setPage(item.id)} aria-current={page === item.id ? 'page' : undefined}>
        <Icon name={item.icon} /><span>{item.label}</span>{item.id === 'incidents' && openCount > 0 && <span className="nav-count">{openCount}</span>}
        {item.id === 'recovery' && data?.actions.some((a) => a.state === 'Awaiting approval') && <span className="nav-count">{data.actions.filter((a) => a.state === 'Awaiting approval').length}</span>}</button>)}</nav>
      <div className="sidebar-bottom">
        <div className="environment-card"><div className="environment-head"><span className={`status-live status-${state.tone}`} />Demo environment</div>
          <span title="Services are real processes and every number is measured from them. The traffic and the failures are generated by a controlled simulator.">Real measurements, simulated workload</span>
          <span>{data ? `${data.overview.services} services · ${data.services[0]?.region ?? 'local'}` : 'connecting'}</span>
          <span>{data ? (data.health.ai_enabled ? `AI · ${data.health.ai_reasoner.replace('openrouter:', '')}` : 'AI · rule-based') : ''}</span></div>
        <button className="user-button" onClick={renameOperator} aria-label={`Operator ${operator}. Select to change the name recorded on approvals.`}><span className="avatar">{operator.slice(0, 1).toUpperCase()}</span><span className="user-meta"><strong>{operator}</strong><small>Approver · change name</small></span><Icon name="chevron" size={15} /></button>
      </div>
    </aside>

    <div className="main-column">
      <header className="topbar"><div className="breadcrumb"><span>Workspace</span><Icon name="chevron" size={15} /><strong>{pageTitles[page]}</strong></div>
        <div className="topbar-actions"><span className="system-state"><span className={`status-live status-${state.tone}`} />{state.text}</span>
          <button className="time-toggle" onClick={() => setUseLocalTime((v) => !v)} aria-pressed={useLocalTime}><Icon name="clock" size={15} />{timeLabel}</button>
          <button className="icon-button" onClick={() => setTheme((t) => t === 'light' ? 'dark' : 'light')} aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`}><Icon name={theme === 'light' ? 'moon' : 'sun'} size={16} /></button></div></header>
      <main id="main-content" className="main-content" tabIndex="-1">
        {isUsingSampleData && <div className="sample-banner"><span className="sample-label">SAMPLE DATA</span><span>Illustrative values are shown. Actions are disabled until the live API is connected.</span></div>}
        {offline && data && <div className="error-banner" role="alert">Connection to the SENTORA API was lost. Showing the last known state; retrying every {POLL_MS / 1000}s.</div>}
        {notice && <div className={notice.tone === 'bad' ? 'error-banner' : 'notice-banner'} role="status">{notice.message}</div>}
        {!data && error ? <div className="load-error" role="alert"><strong>Dashboard data is unavailable</strong><p>{error}. Check that the SENTORA backend is running, then try again.</p><button className="button-secondary" onClick={() => { setError(''); setRetryCount((c) => c + 1) }}>Try again</button></div>
          : !data ? <div className="loading-state" role="status">Loading live operational data…</div> : <>
            {page === 'overview' && <Overview data={data} onNavigate={setPage} onOpenIncident={setSelectedId} />}
            {page === 'monitoring' && <Monitoring data={data} />}
            {page === 'predictions' && <Predictions data={data} />}
            {page === 'incidents' && <Incidents data={data} useLocalTime={useLocalTime} onOpenIncident={setSelectedId} />}
            {page === 'analysis' && <Analysis data={data} />}
            {page === 'recovery' && <Recovery data={data} operator={operator} onDecide={onDecide} busy={busy} onOpenIncident={setSelectedId} />}
            {page === 'lab' && <Lab data={data} onRun={onRun} onReset={onReset} onTogglePause={onTogglePause} busy={busy} onOpenIncident={setSelectedId} />}
            {page === 'reports' && <Reports data={data} />}
          </>}
      </main>
      <footer className="footer"><span>SENTORA · Autonomous operations for TRIVORA 2026 <span className="footer-divider">·</span> <strong className="footer-brand">Kyrptonics AI</strong></span><span>{isUsingSampleData ? 'Sample environment' : 'Live measurements · simulated workload'} <span className="footer-divider">·</span> refreshes every {POLL_MS / 1000}s</span></footer>
    </div>
    {selectedId && <IncidentDrawer incident={detail} onClose={() => setSelectedId(null)} operator={operator} onDecide={onDecide} busy={busy} />}
  </div>
}

export default App
