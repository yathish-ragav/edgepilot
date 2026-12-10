import { CheckCircle2, LoaderCircle } from 'lucide-react'
import { lazy, Suspense, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { api, ApiError } from './api'
import type { Benchmark, Result, Run, RunDetail, Scenario } from './api'
import { Empty, Notice, useResource } from './components'
import { RunOverview } from './RunSummary'
import { NoRunEvidence } from './EvidenceWorkspace'
import { RenderBoundary } from './RenderBoundary'
import { Operator } from './Operator'
import type { Session } from './Operator'
import { Simulator } from './Simulator'
import { Shell, locationView } from './Shell'
import { About, Overview } from './WorkspaceViews'
import { visiblePolling } from './visiblePolling'
import '@fontsource-variable/inter/wght.css'
import './style.css'

const Lifecycle = lazy(() => import('./RunViews').then(module => ({ default: module.Lifecycle })))
const BundledReplay = lazy(() => import('./BundledReplay').then(module => ({ default: module.BundledReplay })))
const Replay = lazy(() => import('./Replay').then(module => ({ default: module.Replay })))
const Architecture = lazy(() => import('./Architecture').then(module => ({ default: module.Architecture })))
const HistoryView = lazy(() => import('./HistoryView').then(module => ({ default: module.HistoryView })))
const Infrastructure = lazy(() => import('./Topology').then(module => ({ default: module.Infrastructure })))
const BenchmarkView = lazy(() => import('./StudyViews').then(module => ({ default: module.BenchmarkView })))
const EnergyView = lazy(() => import('./StudyViews').then(module => ({ default: module.EnergyView })))
const TrainingView = lazy(() => import('./StudyViews').then(module => ({ default: module.TrainingView })))

function useRun(id: string | null, demo: boolean) {
  const [state, setState] = useState<{ id: string; demo: boolean; detail?: RunDetail; result?: Result; error?: string }>()
  useEffect(() => {
    if (!id) return
    const controller = new AbortController()
    const { signal } = controller
    const runs = demo ? '/demo/runs' : '/runs'
    const stop = visiblePolling(async () => {
      try {
        const detail = await api<RunDetail>(`${runs}/${id}`, { signal })
        if (signal.aborted || document.hidden) return
        if (detail.run.status === 'queued' || detail.run.status === 'running') {
          setState(previous => previous?.id === id && previous.demo === demo && previous.detail?.run.status === detail.run.status
            ? previous : { id, demo, detail })
          return demo ? 1500 : 500
        }
        const result = detail.run.status === 'completed' ? await api<Result>(`${runs}/${id}/result`, { signal }) : undefined
        if (signal.aborted) return
        setState({ id, demo, detail, result })
        stop()
      } catch (failure) {
        if (signal.aborted) return
        const error = failure instanceof Error ? failure.message : 'Run could not be loaded.'
        setState(previous => previous?.id === id && previous.demo === demo && previous.error === error
          ? previous : { id, demo, error })
        if (!(failure instanceof ApiError) || failure.status >= 500) return 2000
        stop()
      }
    }, signal)
    return () => { controller.abort(); stop() }
  }, [id, demo])
  return state?.id === id && state.demo === demo ? state : undefined
}

function App() {
  const [locationKey, setLocationKey] = useState(() => location.href)
  const [preview, setPreview] = useState<Scenario>()
  const [connection, setConnection] = useState<'checking' | 'ready' | 'unavailable'>('checking')
  const [session, setSession] = useState<Session>()
  const [sessionRevision, setSessionRevision] = useState(0)
  const [sessionError, setSessionError] = useState('')
  const operator = session?.operator === true
  const currentUrl = new URL(locationKey)
  const view = locationView(currentUrl.hash)
  const params = currentUrl.searchParams
  const selected = params.get('run')
  const demoRun = session?.demo === true && (params.get('demo') === '1' || !operator)
  const canRun = operator || session?.demo === true
  const latest = useResource<Run[]>(operator && !selected && ['topology', 'execution', 'energy'].includes(view) ? '/runs?limit=4&offset=0' : null)
  const overviewRun = latest?.data?.find(item => item.status === 'completed')?.id
  const bundledReplay = view === 'replay' && (params.get('recording') === 'bundled' || !selected)
  const showRun = !bundledReplay && ['overview', 'simulator', 'topology', 'execution', 'replay', 'energy'].includes(view)
  const state = useRun(canRun && showRun ? selected ?? overviewRun ?? null : null, Boolean(selected && demoRun))
  const benchmark = useResource<Benchmark>(['overview', 'policies', 'energy'].includes(view) ? '/artifacts/benchmark' : null)
  useEffect(() => {
    function change() { setLocationKey(location.href) }
    addEventListener('hashchange', change)
    addEventListener('popstate', change)
    return () => {
      removeEventListener('hashchange', change)
      removeEventListener('popstate', change)
    }
  }, [])
  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    const stop = visiblePolling(async () => {
      let current: Session | undefined
      try {
        current = await api<Session>('/session', { signal })
        if (signal.aborted) return
        const session = current
        setSession(previous => previous?.mode === session.mode && previous.operator === session.operator &&
          previous.demo === session.demo ? previous : session)
        setSessionError('')
      } catch {
        if (signal.aborted) return
        setSession(undefined)
        setSessionError('Operator session is unavailable.')
      }
      if (document.hidden) return
      try {
        await api('/readiness', { signal })
        if (!signal.aborted) setConnection('ready')
      } catch {
        if (!signal.aborted) setConnection('unavailable')
        return 5000
      }
      // Recheck revocable hosted operator sessions while the console is visible.
      if (!current || (current.mode === 'hosted' && current.operator)) return 5000
    }, signal)
    return () => { controller.abort(); stop() }
  }, [sessionRevision])

  function updateSession(next: Session) {
    setSession(next)
    setSessionRevision(value => value + 1)
    if (!next.operator) {
      setPreview(undefined)
      history.replaceState(null, '', location.pathname + location.hash)
      setLocationKey(location.href)
    }
  }

  function open(id: string, target = 'execution', demo = false) {
    setPreview(undefined)
    history.pushState(null, '', `?run=${encodeURIComponent(id)}${demo ? '&demo=1' : ''}#${target}`)
    setLocationKey(location.href)
  }

  const run = state?.detail?.run
  const result = state?.result
  const runUrl = result ? `?run=${encodeURIComponent(result.run.id)}${demoRun ? '&demo=1' : ''}` : undefined
  const runScenario = state?.detail?.scenario
  const scenario = canRun ? (view === 'topology' ? preview ?? runScenario : runScenario) : undefined
  const runState = canRun && (selected || overviewRun) && <div className="stack">
    {!state && <Notice>Loading experiment…</Notice>}
    {state?.error && <Notice error>{state.error}</Notice>}
    {(run?.status === 'queued' || run?.status === 'running') && <div className="run-progress" role="status">
      <LoaderCircle size={19} aria-hidden="true"/><div><strong>{run.status === 'queued' ? 'Waiting for the dispatcher' : 'Simulation running'}</strong>
        <p>{run.status === 'queued' ? 'The experiment is queued. Keep this run link to return to it.' : 'Task results will appear when the worker finishes.'}</p></div></div>}
    {run?.error && <Notice error>{run.error.message}</Notice>}
    {state?.detail && <RunOverview detail={state.detail} result={result} demo={demoRun} />}
  </div>
  const activeRun = run?.status === 'queued' || run?.status === 'running'
  const privateView = (view === 'history' && !operator) || (view === 'simulator' && !canRun)
  return <Shell view={view} connection={connection} canRun={canRun} demo={session?.demo === true && !operator} sessionControl={
    session?.mode === 'hosted' && <details className="operator-menu">
      <summary>{operator ? 'Operator session' : 'Operator sign-in'}</summary>
      <Operator session={session} onSession={updateSession} />
    </details>
  }><RenderBoundary view={view}><Suspense fallback={<Notice>Loading workspace…</Notice>}>
    {privateView && <Empty title="Operator access required">
      <p>{sessionError || (session ? 'Sign in from the header for private history and custom scenarios.' : 'Checking access…')}</p>
      {session?.demo && <p>Visitor results open through their run link in the submitting browser. <a href="#simulator">Run a preset experiment</a>.</p>}
    </Empty>}
    {view === 'overview' && <>
      {benchmark?.error && !benchmark.missing && <Notice error>{benchmark.error}</Notice>}
      <Overview benchmark={benchmark?.data} result={result} runUrl={runUrl} loadingEvidence={!benchmark} />
    </>}
    {canRun && <div hidden={view !== 'simulator'}><Simulator key={operator ? 'operator' : 'demo'} demo={!operator} visible={view === 'simulator'} onRun={id => open(id, 'simulator', !operator)} onValidate={setPreview} preview={preview} activeRun={activeRun} /></div>}
    {canRun && view === 'simulator' && selected && <section aria-label="Persisted experiment" id="lab-results" tabIndex={-1} className="stack lab-results">
      <div className="section-heading lab-result-heading"><div>
        <h2>{result && <CheckCircle2 size={19} aria-hidden="true"/>}{result ? 'Run completed' : 'Persisted experiment'}</h2>
        <p>Configuration and results for this run.</p>
      </div>
      {result && <div className="actions"><a className="button" href="#topology">Inspect infrastructure</a><a className="button" href="#execution">Inspect tasks</a><a className="button primary" href="#replay">Replay experiment</a></div>}
      </div>
      {runState}
    </section>}
    {view === 'topology' && <Infrastructure scenario={scenario} result={preview ? undefined : result} runUrl={runUrl} />}
    {view === 'replay' && (bundledReplay
      ? <BundledReplay /> : result ? <Replay key={result.run.id} result={result} runUrl={runUrl}
        policy={result.run.policy} label={`Recorded experiment · ${result.run.id.slice(0, 8)}`} />
        : <div className="stack">{runState}<NoRunEvidence /></div>)}
    {operator && view === 'history' && <HistoryView onOpen={open} />}
    {view === 'execution' && <div className="stack">
      {!overviewRun && !selected && (!operator || latest ? <NoRunEvidence/> : <Notice>Loading recent experiments…</Notice>)}
      {runState}
      {result && <><div className="actions"><a className="button primary" href={`?run=${encodeURIComponent(result.run.id)}${demoRun ? '&demo=1' : ''}#replay`}>Replay experiment</a></div><Lifecycle key={locationKey} result={result} /></>}
    </div>}
    {view === 'policies' && (benchmark?.data ? <BenchmarkView benchmark={benchmark.data} />
      : benchmark?.missing ? <Empty title="EP-015 benchmark unavailable">Configure the validated export directory and restart the API.</Empty>
      : benchmark?.error ? <Notice error>{benchmark.error}</Notice> : <Notice>Loading benchmark…</Notice>)}
    {view === 'training' && <TrainingView />}
    {view === 'energy' && <div className="stack">
      {!benchmark && <Notice>Loading study energy…</Notice>}
      {benchmark?.error && !benchmark.missing && <Notice error>{benchmark.error}</Notice>}
      <EnergyView benchmark={benchmark?.data} result={result} />
    </div>}
    {view === 'architecture' && <Architecture/>}
    {view === 'about' && <About />}
  </Suspense></RenderBoundary></Shell>
}

createRoot(document.getElementById('root')!).render(<App />)
