import { Download } from 'lucide-react'
import { useState } from 'react'
import { api, number, percent, policyNames } from './api'
import type { Result, Run, RunDetail } from './api'
import { Evidence, KPI, Panel } from './components'

const dateTime = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

export function RunStatus({ run }: { run: Run }) {
  return <span className={`status ${run.status}`}><i />{run.status}</span>
}

export function RunOverview({ detail, result, demo }: { detail: RunDetail; result?: Result; demo: boolean }) {
  const metrics = result?.simulation.metrics
  return <div className="stack">
    {metrics && <div className="kpis">
      <KPI label="Completion" value={percent(metrics.completion_rate)} detail={`${metrics.completed_tasks} / ${metrics.submitted_tasks} submitted`} />
      <KPI label="Deadline misses" value={percent(metrics.deadline_miss_rate)} detail={`${metrics.deadline_misses} / ${metrics.deadline_applicable_tasks} deadline-applicable`} />
      <KPI label="Mean delivery latency" value={metrics.mean_end_to_end_latency_s == null ? '—' : `${number(metrics.mean_end_to_end_latency_s)} s`} detail="Completed tasks · virtual seconds" />
      <KPI label="Modeled energy" value={result ? `${number(result.energy.total_j)} J` : "—"} detail="Synthetic active stages" />
    </div>}
    <Panel title={detail.scenario.scenario_id} subtitle={`${policyNames[detail.run.policy]} · ${detail.run.id}`}>
      <div className="context-line"><RunStatus run={detail.run} />{result && <ExportRun run={detail.run} demo={demo} />}</div>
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

export function ExportRun({ run, demo = false }: { run: Run; demo?: boolean }) {
  const [state, setState] = useState('')
  async function download() {
    setState('Exporting')
    try {
      const result = await api<Result>(`${demo ? '/demo/runs' : '/runs'}/${encodeURIComponent(run.id)}/result`)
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
