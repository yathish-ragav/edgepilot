import type { Data } from 'plotly.js'
import { Download } from 'lucide-react'
import { useState } from 'react'
import { api, number, percent, policyNames } from './api'
import type { Result, Run, RunDetail } from './api'
import { Chart } from './Chart'
import { Empty, Evidence, KPI, Notice, Panel } from './components'
import { focusTimeRange, policyColor } from './researchPresentation'
import { filterTasks, stageColors, stages } from './data'

const dateTime = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

export function RunStatus({ run }: { run: Run }) {
  return <span className={`status ${run.status}`}><i />{run.status}</span>
}

export function RunTable({ runs, onOpen, onPreview, previewId }: {
  runs: Run[]; onOpen: (id: string) => void; onPreview?: (run: Run) => void; previewId?: string
}) {
  if (!runs.length) return <Empty title="No experiments yet"><span>Submit a scenario to start the history.</span></Empty>
  return <div className="table-wrap"><table className="runs-table">
    <thead><tr><th scope="col">Run</th><th scope="col">Policy</th><th scope="col">Status</th>
      <th scope="col">Submitted</th><th scope="col">Wall time</th></tr></thead>
    <tbody>{runs.map(run => <tr key={run.id}>
      <td><button className="text-button mono" onClick={() => onOpen(run.id)}>{run.id.slice(0, 8)}</button>
        {onPreview && <button type="button" className="text-button preview-button" aria-label={`Preview ${run.id.slice(0, 8)}`}
          aria-expanded={previewId === run.id} aria-controls={previewId === run.id ? 'history-preview' : undefined}
          onClick={() => onPreview(run)}>Preview</button>}
        <time className="run-mobile-date" dateTime={run.created_at}>{dateTime.format(new Date(run.created_at))}</time></td>
      <td><i className="policy-dot" style={{ background: policyColor(run.policy) }} />{policyNames[run.policy]}</td><td><RunStatus run={run} /></td>
      <td><time dateTime={run.created_at} title={run.created_at}>{dateTime.format(new Date(run.created_at))}</time></td><td>{run.wall_seconds == null ? '—' : `${number(run.wall_seconds, 3)} s`}</td>
    </tr>)}</tbody>
  </table></div>
}

export function RunOverview({ detail, result }: { detail: RunDetail; result?: Result }) {
  const metrics = result?.simulation.metrics
  return <div className="stack">
    {metrics && <div className="kpis">
      <KPI label="Completion" value={percent(metrics.completion_rate)} detail={`${metrics.completed_tasks} / ${metrics.submitted_tasks} submitted`} />
      <KPI label="Deadline misses" value={percent(metrics.deadline_miss_rate)} detail={`${metrics.deadline_misses} / ${metrics.deadline_applicable_tasks} deadline-applicable`} />
      <KPI label="Mean delivery latency" value={metrics.mean_end_to_end_latency_s == null ? '—' : `${number(metrics.mean_end_to_end_latency_s)} s`} detail="Completed tasks · virtual seconds" />
      <KPI label="Modeled energy" value={result ? `${number(result.energy.total_j)} J` : "—"} detail="Synthetic active stages" />
    </div>}
    <Panel title={detail.scenario.scenario_id} subtitle={`${policyNames[detail.run.policy]} · ${detail.run.id}`}>
      <div className="context-line"><RunStatus run={detail.run} />{result && <ExportRun run={detail.run} />}</div>
      <dl className="facts">
        <div><dt>Wall-clock execution</dt><dd>{detail.run.wall_seconds == null ? '—' : `${number(detail.run.wall_seconds, 3)} s`}</dd></div>
        <div><dt>Virtual makespan</dt><dd>{metrics?.makespan_s == null ? '—' : `${number(metrics.makespan_s)} s`}</dd></div>
        <div><dt>Scenario tasks</dt><dd>{detail.scenario.tasks.length}</dd></div>
        <div><dt>Submitted</dt><dd><time dateTime={detail.run.created_at}>{dateTime.format(new Date(detail.run.created_at))}</time></dd></div>
      </dl>
      <Evidence data={{ policy: detail.policy_configuration, provenance: detail.provenance }} />
    </Panel>
  </div>
}

export function Lifecycle({ result }: { result: Result }) {
  const requested = new URLSearchParams(location.hash.split('?')[1]).get('task')
  const [selected, setSelected] = useState(requested ?? '')
  const [query, setQuery] = useState('')
  const [outcome, setOutcome] = useState('')
  const [focused, setFocused] = useState(false)
  const tasks = result.simulation.tasks
  const matches = filterTasks(tasks, query, outcome)
  const task = matches.find(item => item.task_id === selected) ?? matches[0]
  const metrics = result.simulation.metrics
  const origin = result.scenario.tasks.find(item => item.task_id === task?.task_id)
  const intervals = task ? stages(task) : []
  const ends = result.scenario.tasks.map(item => item.deadline_time_s).concat(
    tasks.flatMap(item => item.terminal_time_s == null ? [] : [item.terminal_time_s]))
  const timeEnd = Math.max(1, ...ends)
  const visibleRange = focused ? focusTimeRange([origin?.arrival_time_s, origin?.deadline_time_s,
    task?.terminal_time_s, ...intervals.flatMap(stage => [stage.start, stage.end])]) : [0, timeEnd * 1.025]
  return <div className="stack">
    <div className="split explorer-split">
    <Panel title="Task execution timeline" subtitle={focused ? "Selected task · virtual time" : "Shared time scale across tasks in this run"}>
      <div className="toolbar">
        <label htmlFor="task-filter">Filter tasks<input id="task-filter" type="search" value={query} onChange={event => setQuery(event.target.value)} placeholder="Task identifier" /></label>
        <div className="field"><label htmlFor="task-outcome">Outcome</label><select id="task-outcome" value={outcome} onChange={event => setOutcome(event.target.value)}>
          <option value="">All outcomes</option>{[...new Set(tasks.map(item => item.status))].map(status => <option key={status}>{status}</option>)}</select></div>
        <div className="field"><label htmlFor="timeline-task">Task</label><select id="timeline-task" value={task?.task_id ?? ''} disabled={!task} onChange={event => setSelected(event.target.value)}>
          {!task && <option>No matching tasks</option>}{matches.map(snapshot => <option key={snapshot.task_id}>{snapshot.task_id}</option>)}
        </select></div>
      </div>
      <div className="context-line timeline-controls"><div className="switcher" aria-label="Timeline scale">
        <button type="button" aria-pressed={!focused} onClick={() => setFocused(false)}>Full run</button>
        <button type="button" aria-pressed={focused} onClick={() => setFocused(true)}>Selected task</button>
      </div><span>{matches.length} of {tasks.length} tasks</span></div>
      <ul className="trace-legend">{Object.entries(stageColors).map(([stage, color]) =>
        <li key={stage}><i style={{ background: color }} />{stage}</li>)}<li><i className="deadline-key" />Deadline</li></ul>
      {task ? <Chart label={`Virtual-time execution stages for ${task.task_id}`} data={[
        ...intervals.flatMap<Data>(({ label, start, end }) => start == null ? [] : end != null && end > start
          ? [{ type: 'bar' as const, orientation: 'h' as const, x: [end - start], y: [label],
            base: [start], name: label, marker: { color: stageColors[label] }, showlegend: false,
            hovertemplate: `${number(start, 6)}–${number(end, 6)} virtual s<extra>${label}</extra>` }]
          : [{ type: 'scatter' as const, mode: 'markers' as const, x: [start], y: [label], name: label,
            marker: { color: stageColors[label], size: 9, symbol: end === start ? 'diamond' : 'circle-open' }, showlegend: false }]),
        { type: 'scatter', mode: 'markers', x: [origin?.arrival_time_s ?? null, task.terminal_time_s],
          y: ['Arrival', 'Terminal'], marker: { color: '#d8d4cb', size: 8, symbol: 'diamond' }, showlegend: false },
      ]} layout={{
        height: 265, margin: { t: 12, l: 85, b: 45, r: 18 },
        yaxis: { categoryorder: 'array', categoryarray: ['Arrival', 'Upload', 'Queue', 'Compute', 'Download', 'Terminal'], autorange: 'reversed' },
        xaxis: { title: { text: 'Virtual time (s)' }, range: visibleRange },
        shapes: origin ? [{ type: 'line', x0: origin.deadline_time_s, x1: origin.deadline_time_s,
          yref: 'paper', y0: 0, y1: 1, line: { color: '#bc8864', dash: 'dot' } }] : [],
      }} /> : <Empty title="No tasks match the filters" />}
    </Panel>
    <Panel title="Task inspector" subtitle={task?.task_id}>
      {task ? <>
        <dl className="inspector-list">
          <div><dt>Outcome</dt><dd>{task.status}</dd></div><div><dt>Deadline</dt><dd>{origin && `${number(origin.deadline_time_s, 6)} s · `}{task.deadline_outcome}</dd></div>
          <div><dt>Assignment</dt><dd>{task.assignment ? `${task.assignment.destination.kind} / ${task.assignment.destination.instance_id} · ${task.assignment.tier}` : '—'}</dd></div>
          <div><dt>Arrival</dt><dd>{number(origin?.arrival_time_s ?? null, 6)} s</dd></div>
          <div><dt>Terminal</dt><dd>Terminal {number(task.terminal_time_s, 6)} s</dd></div>
        </dl>
        {task.failure_reason && <Notice error>{task.failure_reason}</Notice>}
        <div className="table-wrap"><table><thead><tr><th>Stage</th><th>Start (s)</th><th>End (s)</th><th>Duration (s)</th></tr></thead>
          <tbody>{intervals.map(({ label, start, end, canceled }) => <tr key={label}><td>{label}{canceled && ' · expired'}</td>
            <td>{number(start, 6)}</td><td>{number(end, 6)}</td><td>{number(start != null && end != null ? end - start : null, 6)}</td></tr>)}</tbody></table></div>
        <Evidence data={task} label="Raw task snapshot" />
      </> : <Empty title="No task selected" />}
    </Panel>
    </div>
    <Panel title="Execution analysis" subtitle="Completed, expired and rejected populations are retained">
      <div className="table-wrap"><table><thead><tr><th scope="col">Stage</th><th scope="col">Samples</th><th scope="col">Mean duration (virtual s)</th></tr></thead>
        <tbody>{([['Upload', metrics.upload], ['Queue', metrics.queue_wait], ['Compute', metrics.compute], ['Download', metrics.download]] as const)
          .map(([name, values]) => <tr key={name}><td>{name}</td><td>{values.count}</td><td>{number(values.mean_s, 6)}</td></tr>)}</tbody></table></div>
      <div className="table-wrap"><table><thead><tr><th scope="col">Destination</th><th scope="col">Admissions</th><th scope="col">CPU utilization</th></tr></thead>
        <tbody>{metrics.destinations.map(({ destination, admitted_tasks, cpu_utilization }) => <tr key={JSON.stringify(destination)}>
          <td>{destination.kind} / {destination.instance_id}</td><td>{admitted_tasks}</td><td>{percent(cpu_utilization)}</td></tr>)}</tbody></table></div>
      <p className="metadata">{metrics.completed_tasks} completed · {metrics.on_time_completions} on time · {metrics.expired_tasks} expired · {metrics.rejected_tasks} rejected. P95 delivery latency for completed tasks {number(metrics.p95_end_to_end_latency_s)} virtual s.</p>
      <Evidence data={metrics.cpu_tiers} label="Admitted CPU allocation tiers" />
    </Panel>
  </div>
}

export function RunEnergy({ result }: { result: Result }) {
  const { energy, simulation } = result
  const metrics = simulation.metrics
  return <Panel title="Selected run" subtitle={result.scenario.scenario_id}>
    <div className="kpis">
      <KPI label="Total attributable" value={`${number(energy.total_j)} J`} detail="All observed active stages" />
      <KPI label="Per submitted task" value={number(energy.mean_j_per_submitted)} detail={`J · ${metrics.submitted_tasks} submissions`} />
      <KPI label="Per completed task" value={number(energy.j_per_completed)} detail={`J · ${metrics.completed_tasks} completions`} />
      <KPI label="Per on-time task" value={number(energy.j_per_on_time_completed)} detail={`J · ${metrics.on_time_completions} on-time completions`} />
    </div>
    <div className="table-wrap"><table><thead><tr><th scope="col">Component</th><th scope="col">Joules</th></tr></thead><tbody>
      {Object.entries(energy.breakdown).map(([key, value]) => <tr key={key}><td>{key.replace(/_j$/, '').replaceAll('_', ' ')}</td><td>{number(value)}</td></tr>)}
    </tbody></table></div>
    <Evidence data={result.power_w} label="Synthetic power assumptions (W)" />
  </Panel>
}


export function ExportRun({ run }: { run: Run }) {
  const [state, setState] = useState('')
  async function download() {
    setState('Exporting')
    try {
      const result = await api<Result>(`/runs/${run.id}/result`)
      const url = URL.createObjectURL(new Blob([JSON.stringify(result, null, 2)], { type: 'application/json' }))
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = `edgepilot-${run.id}.json`
      anchor.click()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
      setState('')
    } catch (error) {
      setState(error instanceof Error ? error.message : 'Export failed')
    }
  }
  return <div className="export-control"><button className="button" type="button" disabled={state === 'Exporting'} onClick={() => void download()}>
    <Download size={14} aria-hidden="true" />Export JSON</button>
    {state && <span role={state === 'Exporting' ? 'status' : 'alert'}>{state}</span>}</div>
}
