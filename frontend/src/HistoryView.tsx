import { useState } from 'react'
import { number, percent, policyNames } from './api'
import type { Result, Run, RunDetail } from './api'
import { Empty, Notice, Panel, useResource } from './components'
import { RunTable } from './RunViews'
import { ExportRun, RunStatus } from './RunSummary'

export function HistoryView({ onOpen }: { onOpen: (id: string) => void }) {
  const [offset, setOffset] = useState(0)
  const [status, setStatus] = useState('')
  const [query, setQuery] = useState('')
  const [preview, setPreview] = useState<Run>()
  const limit = 25
  const history = useResource<Run[]>(`/runs?limit=${limit}&offset=${offset}`)
  const runs = history?.data ?? []
  const filtered = runs.filter(run => (!status || run.status === status)
    && `${run.id} ${policyNames[run.policy]}`.toLowerCase().includes(query.trim().toLowerCase()))
  const selected = filtered.find(run => run.id === preview?.id)
  const detail = useResource<RunDetail>(selected ? `/runs/${selected.id}` : null)
  const result = useResource<Result>(selected?.status === 'completed' ? `/runs/${selected.id}/result` : null)
  return <Panel title="Persisted runs" subtitle="Newest submissions first · filters apply to the current page">
    <div className="toolbar">
      <label htmlFor="run-filter">Filter by run or policy<input id="run-filter" type="search" placeholder="Run ID or policy" value={query} onChange={event => setQuery(event.target.value)} /></label>
      <div className="field"><label htmlFor="run-status">Status</label><select id="run-status" value={status} onChange={event => setStatus(event.target.value)}>
        <option value="">All statuses</option>{['completed', 'queued', 'running', 'failed'].map(item => <option key={item}>{item}</option>)}
      </select></div>
    </div>
    {!history ? <Notice>Loading experiments…</Notice> : history.error ? <Notice error>{history.error}</Notice>
      : filtered.length || !runs.length ? <RunTable runs={filtered} onOpen={onOpen} previewId={selected?.id}
        onPreview={run => setPreview(current => current?.id === run.id ? undefined : run)} /> : <Empty title="No runs match the filters" />}
    {selected && <section className="history-preview" id="history-preview" aria-label="Run preview">
      <div className="context-line"><div><h3>{detail?.data?.scenario.scenario_id ?? 'Run preview'}</h3>
        <span className="code-tag">{selected.id}</span></div><RunStatus run={selected} /></div>
      {!detail && <p className="metadata" role="status">Loading effective scenario…</p>}
      {detail?.error && <Notice error>{detail.error}</Notice>}
      {selected.error && <Notice error>{selected.error.message}</Notice>}
      {result?.error && <Notice error>{result.error}</Notice>}
      {detail?.data && <dl className="facts">
        <div><dt>Tasks</dt><dd>{detail.data.scenario.tasks.length}</dd></div>
        <div><dt>Destinations</dt><dd>{detail.data.scenario.destinations.length}</dd></div>
        {result?.data && <><div><dt>Completion</dt><dd>{percent(result.data.simulation.metrics.completion_rate)}</dd></div>
          <div><dt>Modeled energy</dt><dd>{number(result.data.energy.total_j)} J</dd></div></>}
      </dl>}
      <div className="actions"><button className="button" type="button" onClick={() => onOpen(selected.id)}>Open experiment</button>
        {result?.data && <ExportRun run={selected} />}</div>
    </section>}
    {(offset > 0 || runs.length === limit) && <div className="actions">
      <button className="button" disabled={!offset} onClick={() => { setPreview(undefined); setOffset(offset - limit) }}>Previous</button>
      <button className="button" disabled={runs.length < limit} onClick={() => { setPreview(undefined); setOffset(offset + limit) }}>Next</button>
    </div>}
  </Panel>
}
