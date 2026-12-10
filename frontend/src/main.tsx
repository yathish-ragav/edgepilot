import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { api, ApiError } from './api'
import type { Benchmark, Result, Run, RunDetail, Scenario } from './api'
import { Empty, Notice, useResource } from './components'
import { Lifecycle, RunOverview } from './RunViews'
import { Replay } from './Replay'
import { Architecture } from './Architecture'
import { NoRunEvidence } from './EvidenceWorkspace'
import { RenderBoundary } from './RenderBoundary'
import { Operator } from './Operator'
import type { Session } from './Operator'
import { Simulator } from './Simulator'
import { BenchmarkView, EnergyView, TrainingView } from './StudyViews'
import { Shell, locationView } from './Shell'
import { Infrastructure } from './Topology'
import { About, HistoryView, Overview } from './WorkspaceViews'
import '@fontsource-variable/inter/wght.css'
import './style.css'

function useRun(id: string | null, demo: boolean) {
  const [state, setState] = useState<{ id: string; demo: boolean; detail?: RunDetail; result?: Result; error?: string }>()
  useEffect(() => {
    if (!id) return
    const abort = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    const runs = demo ? '/demo/runs' : '/runs'
    async function refresh() {
      try {
        const detail = await api<RunDetail>(`${runs}/${id}`, { signal: abort.signal })
        const result = detail.run.status === 'completed'
          ? await api<Result>(`${runs}/${id}/result`, { signal: abort.signal }) : undefined
        if (abort.signal.aborted || !id) return
        setState({ id, demo, detail, result })
        if (detail.run.status === 'queued' || detail.run.status === 'running') timer = setTimeout(refresh, demo ? 1500 : 500)
      } catch (failure) {
        if (!abort.signal.aborted && id) {
          setState({ id, demo, error: failure instanceof Error ? failure.message : 'Run could not be loaded.' })
          if (!(failure instanceof ApiError) || failure.status >= 500) timer = setTimeout(refresh, 2000)
        }
      }
    }
    void refresh()
    return () => { abort.abort(); clearTimeout(timer) }
  }, [id, demo])
  return state?.id === id && state.demo === demo ? state : undefined
}

function App() {
  const [locationKey, setLocationKey] = useState(() => location.href)
  const [preview, setPreview] = useState<Scenario>()
  const [connection, setConnection] = useState<'checking' | 'ready' | 'unavailable'>('checking')
  const [session, setSession] = useState<Session>()
  const [sessionError, setSessionError] = useState('')
  const operator = session?.operator === true
  const view = locationView()
  useEffect(() => { window.scrollTo(0, 0) }, [view])
  const params = new URL(locationKey).searchParams
  const selected = params.get('run')
  const demoRun = session?.demo === true && (params.get('demo') === '1' || !operator)
  const canRun = operator || session?.demo === true
  const latest = useResource<Run[]>(operator && !selected && ['overview', 'topology', 'execution', 'replay', 'energy'].includes(view) ? '/runs?limit=4&offset=0' : null)
  const overviewRun = latest?.data?.find(item => item.status === 'completed')?.id
  const state = useRun(canRun ? selected ?? overviewRun ?? null : null, Boolean(selected && demoRun))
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
    const abort = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    async function check() {
      try {
        try {
          const current = await api<Session>('/session', { signal: abort.signal })
          if (!abort.signal.aborted) {
            setSession(current)
            setSessionError('')
          }
        } catch {
          if (!abort.signal.aborted) {
            setSession(undefined)
            setSessionError('Operator session is unavailable.')
          }
        }
        await api('/readiness', { signal: abort.signal })
        if (!abort.signal.aborted) setConnection('ready')
      } catch {
        if (!abort.signal.aborted) setConnection('unavailable')
      }
      if (!abort.signal.aborted) timer = setTimeout(check, 5000)
    }
    void check()
    return () => { abort.abort(); clearTimeout(timer) }
  }, [])

  function updateSession(next: Session) {
    setSession(next)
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
  const runScenario = state?.detail?.scenario
  const scenario = canRun ? (view === 'topology' ? preview ?? runScenario : runScenario) : undefined
  const runState = canRun && (selected || overviewRun) && <div className="stack">
    {!state && <Notice>Loading experiment…</Notice>}
    {state?.error && <Notice error>{state.error}</Notice>}
    {state?.detail && <RunOverview detail={state.detail} result={result} />}
    {(run?.status === 'queued' || run?.status === 'running') && <Notice>Simulation {run.status}. Results appear after the run finishes.</Notice>}
    {run?.error && <Notice error>{run.error.message}</Notice>}
  </div>
  const privateView = (view === 'history' && !operator) || (view === 'simulator' && !canRun)
  return <Shell view={view} connection={connection} canRun={canRun} demo={session?.demo === true && !operator} sessionControl={
    session?.mode === 'hosted' && <details className="operator-menu">
      <summary>{operator ? 'Operator session' : 'Operator sign-in'}</summary>
      <Operator session={session} onSession={updateSession} />
    </details>
  }><RenderBoundary view={view}>
    {privateView && <Empty title="Operator access required">
      {sessionError || (session ? 'Sign in from the header to submit and inspect private experiments.' : 'Checking access…')}
    </Empty>}
    {view === 'overview' && <>
      {!benchmark && <Notice>Loading EP-015 evidence…</Notice>}
      {latest?.error && <Notice error>{latest.error}</Notice>}
      {benchmark?.error && !benchmark.missing && <Notice error>{benchmark.error}</Notice>}
      <Overview benchmark={benchmark?.data} result={result} scenario={scenario} onOpen={open} />
    </>}
    {canRun && <div hidden={view !== 'simulator'}><Simulator key={operator ? 'operator' : 'demo'} demo={!operator} onRun={id => open(id, 'simulator', !operator)} onValidate={setPreview} preview={preview} /></div>}
    {canRun && view === 'simulator' && selected && <section aria-label="Persisted experiment" className="stack lab-results">
      <div className="section-heading"><h2>Persisted experiment</h2><p>Recorded inputs and results for this run. Form edits apply to the next submission.</p></div>
      {runState}
      {result && <div className="actions"><a className="button" href="#topology">Inspect infrastructure</a><a className="button" href="#execution">Inspect tasks</a><a className="button primary" href="#replay">Replay experiment</a></div>}
    </section>}
    {view === 'topology' && <Infrastructure scenario={scenario} result={preview ? undefined : result} />}
    {view === 'replay' && (result ? <Replay key={result.run.id} result={result} /> : <div className="stack">{runState}{operator && !latest && !selected ? <Notice>Loading recent experiments…</Notice> : !overviewRun ? <NoRunEvidence/> : state?.detail?.run.status === 'failed' ? <NoRunEvidence/> : null}</div>)}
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
  </RenderBoundary></Shell>
}

createRoot(document.getElementById('root')!).render(<App />)
