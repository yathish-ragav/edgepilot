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
import { Simulator } from './Simulator'
import { BenchmarkView, EnergyView, TrainingView } from './StudyViews'
import { Shell, locationView } from './Shell'
import { Infrastructure } from './Topology'
import { About, HistoryView, Overview } from './WorkspaceViews'
import '@fontsource-variable/inter/wght.css'
import './style.css'

function useRun(id: string | null) {
  const [state, setState] = useState<{ id: string; detail?: RunDetail; result?: Result; error?: string }>()
  useEffect(() => {
    if (!id) return
    const abort = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    async function refresh() {
      try {
        const detail = await api<RunDetail>(`/runs/${id}`, { signal: abort.signal })
        const result = detail.run.status === 'completed'
          ? await api<Result>(`/runs/${id}/result`, { signal: abort.signal }) : undefined
        if (abort.signal.aborted || !id) return
        setState({ id, detail, result })
        if (detail.run.status === 'queued' || detail.run.status === 'running') timer = setTimeout(refresh, 500)
      } catch (failure) {
        if (!abort.signal.aborted && id) {
          setState({ id, error: failure instanceof Error ? failure.message : 'Run could not be loaded.' })
          if (!(failure instanceof ApiError) || failure.status >= 500) timer = setTimeout(refresh, 2000)
        }
      }
    }
    void refresh()
    return () => { abort.abort(); clearTimeout(timer) }
  }, [id])
  return state?.id === id ? state : undefined
}

function App() {
  const [locationKey, setLocationKey] = useState(() => location.href)
  const [preview, setPreview] = useState<Scenario>()
  const [connection, setConnection] = useState<'checking' | 'ready' | 'unavailable'>('checking')
  const view = locationView()
  useEffect(() => { window.scrollTo(0, 0) }, [view])
  const selected = new URL(locationKey).searchParams.get('run')
  const latest = useResource<Run[]>(!selected && ['overview', 'topology', 'execution', 'replay', 'energy'].includes(view) ? '/runs?limit=4&offset=0' : null)
  const overviewRun = latest?.data?.find(item => item.status === 'completed')?.id
  const state = useRun(selected ?? overviewRun ?? null)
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

  function open(id: string, target = 'execution') {
    setPreview(undefined)
    history.pushState(null, '', `?run=${encodeURIComponent(id)}#${target}`)
    setLocationKey(location.href)
  }

  const run = state?.detail?.run
  const result = state?.result
  const runScenario = state?.detail?.scenario
  const scenario = view === 'topology' ? preview ?? runScenario : runScenario
  const runState = (selected || overviewRun) && <div className="stack">
    {!state && <Notice>Loading experiment…</Notice>}
    {state?.error && <Notice error>{state.error}</Notice>}
    {state?.detail && <RunOverview detail={state.detail} result={result} />}
    {(run?.status === 'queued' || run?.status === 'running') && <Notice>Simulation {run.status}. Results appear after the run finishes.</Notice>}
    {run?.error && <Notice error>{run.error.message}</Notice>}
  </div>
  return <Shell view={view} connection={connection}><RenderBoundary view={view}>
    {view === 'overview' && <>
      {!benchmark && <Notice>Loading EP-015 evidence…</Notice>}
      {latest?.error && <Notice error>{latest.error}</Notice>}
      {benchmark?.error && !benchmark.missing && <Notice error>{benchmark.error}</Notice>}
      <Overview benchmark={benchmark?.data} result={result} scenario={scenario} onOpen={open} />
    </>}
    <div hidden={view !== 'simulator'}><Simulator onRun={id => open(id, 'simulator')} onValidate={setPreview} preview={preview} /></div>
    {view === 'simulator' && selected && <section aria-label="Persisted experiment" className="stack lab-results">
      <div className="section-heading"><h2>Persisted experiment</h2><p>Recorded inputs and results for this run. Form edits apply to the next submission.</p></div>
      {runState}
      {result && <div className="actions"><a className="button" href="#topology">Inspect infrastructure</a><a className="button" href="#execution">Inspect tasks</a><a className="button primary" href="#replay">Replay experiment</a></div>}
    </section>}
    {view === 'topology' && <Infrastructure scenario={scenario} result={preview ? undefined : result} />}
    {view === 'replay' && (result ? <Replay key={result.run.id} result={result} /> : <div className="stack">{runState}{!latest && !selected ? <Notice>Loading recent experiments…</Notice> : !overviewRun && !selected ? <NoRunEvidence/> : state?.detail?.run.status === 'failed' ? <NoRunEvidence/> : null}</div>)}
    {view === 'history' && <HistoryView onOpen={open} />}
    {view === 'execution' && <div className="stack">
      {!selected && !overviewRun && (latest ? <NoRunEvidence/> : <Notice>Loading recent experiments…</Notice>)}
      {runState}
      {result && <><div className="actions"><a className="button primary" href={`?run=${encodeURIComponent(result.run.id)}#replay`}>Replay experiment</a></div><Lifecycle key={locationKey} result={result} /></>}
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
