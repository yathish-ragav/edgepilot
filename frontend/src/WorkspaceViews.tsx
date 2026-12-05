import { useState } from 'react'
import { ArrowUpRight } from 'lucide-react'
import { number, percent, policyNames } from './api'
import type { Benchmark, Result, Run, RunDetail, Scenario } from './api'
import { PolicyScorecard, ResearchArchive, RunEvidence } from './EvidenceWorkspace'
import { ArchitectureStrip } from './Architecture'
import { Empty, KPI, Notice, Panel, useResource } from './components'
import { ExportRun, RunStatus, RunTable } from './RunViews'
import { TopologyCanvas } from './Topology'
import { pointsDifference } from './researchPresentation'

export function HistoryView({ onOpen, latest = false }: { onOpen: (id: string) => void; latest?: boolean }) {
  const [offset, setOffset] = useState(0)
  const [status, setStatus] = useState('')
  const [query, setQuery] = useState('')
  const [preview, setPreview] = useState<Run>()
  const limit = latest ? 4 : 25
  const history = useResource<Run[]>(`/runs?limit=${limit}&offset=${offset}`)
  const runs = history?.data ?? []
  const filtered = runs.filter(run => (!status || run.status === status)
    && `${run.id} ${policyNames[run.policy]}`.toLowerCase().includes(query.trim().toLowerCase()))
  const selected = filtered.find(run => run.id === preview?.id)
  const detail = useResource<RunDetail>(selected ? `/runs/${selected.id}` : null)
  const result = useResource<Result>(selected?.status === 'completed' ? `/runs/${selected.id}/result` : null)
  return <Panel title={latest ? 'Recent experiments' : 'Persisted runs'}
    subtitle={latest ? 'Latest submissions to this workspace' : 'Newest submissions first · filters apply to the current page'}
    action={latest && <a className="text-button" href="#history">View history <ArrowUpRight size={13} /></a>}>
    {!latest && <div className="toolbar">
      <label htmlFor="run-filter">Filter by run or policy<input id="run-filter" type="search" placeholder="Run ID or policy" value={query} onChange={event => setQuery(event.target.value)} /></label>
      <div className="field"><label htmlFor="run-status">Status</label><select id="run-status" value={status} onChange={event => setStatus(event.target.value)}>
        <option value="">All statuses</option>{['completed', 'queued', 'running', 'failed'].map(item => <option key={item}>{item}</option>)}
      </select></div>
    </div>}
    {!history ? <Notice>Loading experiments…</Notice> : history.error ? <Notice error>{history.error}</Notice>
      : filtered.length || !runs.length ? <RunTable runs={filtered} onOpen={onOpen} previewId={selected?.id}
        onPreview={latest ? undefined : run => setPreview(current => current?.id === run.id ? undefined : run)} /> : <Empty title="No runs match the filters" />}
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
    {!latest && (offset > 0 || runs.length === limit) && <div className="actions">
      <button className="button" disabled={!offset} onClick={() => { setPreview(undefined); setOffset(offset - limit) }}>Previous</button>
      <button className="button" disabled={runs.length < limit} onClick={() => { setPreview(undefined); setOffset(offset + limit) }}>Next</button>
    </div>}
  </Panel>
}

export function Overview({ benchmark, result, scenario, onOpen }: {
  benchmark?: Benchmark; result?: Result; scenario?: Scenario; onOpen: (id: string) => void
}) {
  const [policy, setPolicy] = useState('optimized_dqn')
  const [dataset, setDataset] = useState<'study' | 'run'>()
  const shownDataset = dataset === 'run' && result ? 'run' : benchmark ? 'study' : 'run'
  const activeRun = shownDataset === 'run' ? result : undefined
  const metrics = activeRun?.simulation.metrics
  const summary = shownDataset === 'study' ? benchmark?.summary[policy] : undefined
  const shown = benchmark?.summary
  const labels = Object.keys(shown ?? {})
  const reference = shown?.reference_dqn
  const leader = shown?.['earliest-delivery']
  const optimized = shown?.optimized_dqn
  const completionDelta = optimized && reference ? pointsDifference(optimized.completion_rate.mean, reference.completion_rate.mean) : null
  const missDelta = optimized && reference ? pointsDifference(optimized.deadline_miss_rate.mean, reference.deadline_miss_rate.mean) : null
  const showDeltas = shownDataset === 'study' && policy === 'optimized_dqn'
  const values = metrics ? [
    [percent(metrics.completion_rate), `${metrics.completed_tasks} / ${metrics.submitted_tasks} submitted`],
    [percent(metrics.deadline_miss_rate), `${metrics.deadline_misses} / ${metrics.deadline_applicable_tasks} applicable`],
    [`${number(metrics.mean_end_to_end_latency_s)} s`, 'Completed tasks · virtual time'],
    [`${number(activeRun?.energy.total_j ?? null)} J`, 'All modeled active stages'],
  ] : summary ? [
    [percent(summary.completion_rate.mean), showDeltas && completionDelta ? `${completionDelta} vs reference DQN` : 'All submitted tasks'],
    [percent(summary.deadline_miss_rate.mean), showDeltas && missDelta ? `${missDelta} vs reference DQN` : 'Deadline-applicable tasks'],
    [`${number(summary.mean_end_to_end_latency_s.mean)} s`, 'Completed tasks · virtual time'],
    [`${number(summary.total_j.mean)} J`, 'Mean per workload'],
  ] : []
  return <div className="stack research-overview">
    <div className="context-line study-context">
      <div><strong>{activeRun ? activeRun.scenario.scenario_id : benchmark ? 'EP-015 held-out study' : 'No study selected'}</strong>
        {' · '}{activeRun ? policyNames[activeRun.run.policy] : benchmark ? `${benchmark.final_seeds.length} workload seed blocks · ${benchmark.run_count} paired simulations` : 'Study evidence unavailable'}</div>
      <div className="top-actions overview-controls">
      {shownDataset === 'study' && shown && <div className="inline-field"><label htmlFor="overview-policy">Policy</label>
        <select id="overview-policy" value={policy} onChange={event => setPolicy(event.target.value)}>
          {labels.map(name => <option key={name} value={name}>{policyNames[name]}</option>)}
        </select></div>}
        {result && shown && <div className="inline-field"><label htmlFor="overview-dataset">Dataset</label>
          <select id="overview-dataset" value={shownDataset} onChange={event => setDataset(event.target.value === 'study' ? 'study' : 'run')}>
            <option value="run">Console run</option><option value="study">EP-015 study</option>
          </select>
        </div>}
        {activeRun && <a href={`?run=${encodeURIComponent(activeRun.run.id)}#execution`}>Open selected run <ArrowUpRight size={13} /></a>}
      </div>
    </div>
    {values.length ? <div className="kpis">
      {['Completion rate', 'Deadline miss rate', 'Mean delivery latency', 'Modeled energy'].map((label, index) =>
        <KPI key={label} label={label} value={values[index][0]} detail={values[index][1]} />)}
    </div> : <Empty title="No metrics available"><a href="#simulator">Run a simulation</a> or load the EP-015 study.</Empty>}
    {leader && <div className="finding-strip"><i className="policy-dot" style={{background:'var(--success)'}}/><div><strong>Earliest delivery leads overall</strong><p>Optimized DQN improves on its reference; the strongest comparator still leads completion and deadline adherence.</p></div><div className="finding-values"><b>{percent(leader.completion_rate.mean)} completion</b><b>{percent(leader.deadline_miss_rate.mean)} misses</b></div></div>}
    <div className="command-grid">
      {benchmark ? <PolicyScorecard benchmark={benchmark}/> : <Panel title="Held-out policy evidence"><Empty title="Benchmark artifacts unavailable"/></Panel>}
      <section className="fabric-preview"><header><div><span className="eyebrow">Recorded infrastructure</span><h2>Execution fabric</h2><p>{scenario ? `${scenario.scenario_id} · separate scenario context` : 'Select or validate a scenario'}</p></div><a href={result ? `?run=${encodeURIComponent(result.run.id)}#topology` : '#topology'}>Explorer <ArrowUpRight size={14}/></a></header>
        {scenario ? <><TopologyCanvas scenario={scenario} compact/><div className="fabric-summary"><span><b>{scenario.destinations.length}</b> destinations</span><span><b>{scenario.links.length}</b> routes</span><span><b>{scenario.tasks.length}</b> tasks</span></div></> : <Empty title="No effective topology"><a href="#simulator">Validate a scenario</a></Empty>}
        {result && <a className="button fabric-replay" href={`?run=${encodeURIComponent(result.run.id)}#replay`}>Open simulation replay <ArrowUpRight size={14}/></a>}
      </section>
    </div>
    {result && <RunEvidence result={result}/>}
    <ArchitectureStrip/>
    <ResearchArchive/>
    <HistoryView latest onOpen={onOpen} />
  </div>
}

export function About() {
  return <div className="stack">
    <Panel title="Academic project" subtitle="EdgePilot research platform · EP-015 evidence">
      <div className="about-title">An Intelligent Deep Reinforcement Learning Framework for Dynamic Resource Allocation and Task Offloading in Edge-Cloud Computing Networks</div>
      <p>EdgePilot compares learned offloading and CPU allocation with deterministic policies on reproducible synthetic workloads.</p>
      <p><a href="https://github.com/yathish-ragav/edgepilot">GitHub repository <ArrowUpRight size={13} /></a></p>
    </Panel>
    <div className="split">
      <Panel title="Methodology and findings">
        <p>Policies share the same admission safety and deterministic event engine. EP-015 compares fixed destination, earliest-delivery, reference DQN and validation-selected DQN policies on paired held-out workload seeds.</p>
        <div className="table-wrap"><table><thead><tr><th>Policy</th><th>Completion</th><th>Deadline misses</th></tr></thead>
          <tbody><tr><td>Earliest delivery</td><td>98.83%</td><td>14.61%</td></tr>
            <tr><td>Optimized DQN</td><td>89.51%</td><td>23.75%</td></tr>
            <tr><td>Reference DQN</td><td>86.93%</td><td>26.61%</td></tr></tbody></table></div>
        <p className="metadata">Published EP-015 overall seed-block means. Completion uses all submissions. Deadline misses use deadline-applicable tasks.</p>
        <p><a href="https://github.com/yathish-ragav/edgepilot/blob/main/docs/development/ep-015-research-results.md">Read the EP-015 protocol and evidence <ArrowUpRight size={13} /></a></p>
      </Panel>
      <Panel title="Platform scope">
        <p>The console uses React and Plotly, with FastAPI dispatching simulations over the existing research engine and PostgreSQL storing experiment evidence.</p>
        <p>Infrastructure, directional links and energy are simulated. Stage timings use virtual seconds. Energy excludes idle draw and physical platform effects.</p>
        <h3 className="section-label">Reproducibility</h3>
        <p>Persisted runs retain the effective scenario, policy configuration and source provenance. The offline study records splits, seeds and checkpoint digests.</p>
        <h3 className="section-label">Release plan</h3>
        <p>v1.0.0 is planned as the first stable research simulation release after EP-017. Dynamic networking, real-time telemetry and physical edge-cloud orchestration are proposed future work.</p>
      </Panel>
    </div>
  </div>
}
