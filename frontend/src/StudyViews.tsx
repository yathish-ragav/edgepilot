import { useState } from 'react'
import { number, percent, policyNames } from './api'
import type { Benchmark, Identity, Result, Training } from './api'
import { Chart } from './Chart'
import { Empty, Evidence, KPI, Notice, Panel, useResource } from './components'
import { StudyMatrix } from './EvidenceWorkspace'
import { RunEnergy } from './RunViews'
import { policyColor, rollingMean } from './researchPresentation'

const grid = '#3d4237'

const metrics = [
  { key: 'completion_rate', name: 'Completion', unit: '%', rate: true, population: 'All submitted tasks' },
  { key: 'deadline_miss_rate', name: 'Deadline misses', unit: '%', rate: true, population: 'Deadline-applicable tasks, excluding rejections' },
  { key: 'mean_end_to_end_latency_s', name: 'Mean delivery latency', unit: 'virtual s', rate: false, population: 'Completed tasks' },
  { key: 'p95_end_to_end_latency_s', name: 'P95 delivery latency', unit: 'virtual s', rate: false, population: 'Completed tasks' },
  { key: 'throughput_tasks_per_s', name: 'Throughput', unit: 'tasks / virtual s', rate: false, population: 'Completed tasks per virtual second' },
  { key: 'total_j', name: 'Modeled energy', unit: 'J / workload', rate: false, population: 'All modeled active stages' },
] as const

export function BenchmarkView({ benchmark }: { benchmark: Benchmark }) {
  const [condition, setCondition] = useState('')
  const [metricKey, setMetric] = useState<string>(metrics[0].key)
  const metric = metrics.find(item => item.key === metricKey) ?? metrics[0]
  const summary = benchmark.conditions[condition] ?? benchmark.summary
  const names = Object.keys(summary)
  const format = metric.rate ? percent : number
  return <div className="stack">
    <Panel title="Held-out policy comparison" subtitle={`EP-015 · ${benchmark.run_count} study runs · ${benchmark.tasks_per_workload} tasks per workload`}>
      <div className="toolbar">
        <div className="field"><label htmlFor="benchmark-metric">Metric</label><select id="benchmark-metric" value={metricKey} onChange={event => setMetric(event.target.value)}>
          {metrics.map(item => <option key={item.key} value={item.key}>{item.name}</option>)}
        </select></div>
        <div className="field"><label htmlFor="benchmark-condition">Workload / infrastructure</label><select id="benchmark-condition" value={condition} onChange={event => setCondition(event.target.value)}>
          <option value="">All conditions</option>
          {Object.keys(benchmark.conditions).map(key => <option key={key} value={key}>{key.replace('/', ' / ')}</option>)}
        </select></div>
      </div>
      <Chart label={`Held-out ${metric.name.toLowerCase()} with sample variability`}
        data={[{ type: 'bar', orientation: 'h', name: metric.name, y: names.map(name => policyNames[name]),
          x: names.map(name => summary[name][metric.key].mean),
          error_x: { type: 'data', array: names.map(name => summary[name][metric.key].sample_sd),
            visible: true, color: '#c5c2b9', thickness: 1.1 },
          customdata: names.map(name => summary[name][metric.key].n),
          marker: { color: names.map(policyColor) },
          hovertemplate: metric.rate ? '%{x:.2%} · %{customdata} seed blocks<extra>%{y}</extra>' :
            `%{x:.3f} ${metric.unit} · %{customdata} seed blocks<extra>%{y}</extra>` }]}
        layout={{ height: 323, margin: { t: 8, l: 100, b: 50, r: 61 },
          xaxis: { rangemode: 'tozero', title: { text: `${metric.name} (${metric.unit})` }, tickformat: metric.rate ? '.0%' : undefined },
          yaxis: { autorange: 'reversed', showgrid: false, tickfont: { size: 10 } },
          annotations: names.flatMap(name => {
            const values = summary[name][metric.key]
            return values.mean == null ? [] : [{ x: values.mean + (values.sample_sd ?? 0), y: policyNames[name],
              text: format(values.mean), showarrow: false, xanchor: 'left', xshift: 6 }]
          }) }} />
      <p className="metadata">{metric.population}. Whiskers show one sample standard deviation across workload seed blocks.</p>
    </Panel>
    <details className="matrix-disclosure"><summary>Explore all workload conditions</summary><StudyMatrix benchmark={benchmark}/></details>
    <Panel title="Policy evidence" subtitle="Seed-block means and sample variability for the selected condition">
      <p className="comparison-lead"><strong>Overall earliest delivery</strong> · {percent(benchmark.summary['earliest-delivery'].completion_rate.mean)} completion · {percent(benchmark.summary['earliest-delivery'].deadline_miss_rate.mean)} deadline misses</p>
      <div className="table-wrap"><table><thead><tr><th scope="col">Policy</th><th scope="col">{metric.name} mean</th><th scope="col">Sample SD</th><th scope="col">Seed blocks</th></tr></thead><tbody>
        {names.map(name => <tr key={name}><td><i className="policy-dot" style={{ background: policyColor(name) }} />{policyNames[name]}</td>
          <td>{format(summary[name][metric.key].mean)}{!metric.rate && ` ${metric.unit}`}</td>
          <td>{format(summary[name][metric.key].sample_sd)}</td><td>{summary[name][metric.key].n}</td></tr>)}
      </tbody></table></div>
      <p className="metadata">Fixed destinations use Medium CPU. Earliest delivery and both DQNs vary allocation tiers. Earliest delivery led completion and deadline misses in the overall study.</p>
      <Evidence data={{
        aggregation: benchmark.aggregation, final_seeds: benchmark.final_seeds, provenance: benchmark.provenance,
        final_sha256: benchmark.final_sha256, protocol_sha256: benchmark.protocol_sha256,
        selection_sha256: benchmark.selection_sha256, models: benchmark.models,
      }} label="Study provenance and model identities" />
    </Panel>
  </div>
}

export function EnergyView({ benchmark, result }: { benchmark?: Benchmark; result?: Result }) {
  const components = [
    ['device_compute_j', 'Local compute', '#a59c8c'], ['device_upload_j', 'Upload', '#8eaa91'],
    ['device_download_j', 'Download', '#bc8864'], ['remote_compute_j', 'Remote compute', '#d2b47f'],
  ] as const
  return <div className="stack">
    <Notice>Analytical estimates from simulated active stages. Energy is outside the DQN reward. The model excludes idle power, network equipment, radio tails, DVFS, and shared-link contention.</Notice>
    {result && <RunEnergy result={result} />}
    {benchmark && <Panel title="Completion and energy trade-off" subtitle="EP-015 seed-block means · active-stage joules per workload">
      <ul className="trace-legend">{Object.keys(benchmark.summary).map(policy =>
        <li key={policy}><i style={{ background: policyColor(policy) }} />{policyNames[policy]}</li>)}</ul>
      <Chart label="Completion versus modeled energy by policy" data={Object.entries(benchmark.summary).map(([policy, row]) => ({
        type: 'scatter', mode: 'markers', name: policyNames[policy], x: [row.total_j.mean], y: [row.completion_rate.mean],
        marker: { color: policyColor(policy), size: policy === 'optimized_dqn' || policy === 'earliest-delivery' ? 12 : 9 },
        hovertemplate: '%{x:.2f} J / workload · %{y:.2%} completion<extra>%{fullData.name}</extra>',
      }))} layout={{ height: 280, showlegend: false, margin: { t: 12, b: 52, l: 65, r: 18 },
        xaxis: { title: { text: 'Modeled energy (J / workload)' } },
        yaxis: { title: { text: 'Completion' }, tickformat: '.0%', range: [0, 1.05] } }} />
      <p className="metadata">Completion uses all submissions. Policy marks represent aggregate workloads, with modeled energy from the frozen EP-015 protocol.</p>
    </Panel>}
    {benchmark && <Panel title="Held-out energy comparison" subtitle="Mean modeled joules per workload, grouped by policy">
      <ul className="trace-legend">{components.map(([key, label, color]) =>
        <li key={key}><i style={{ background: color }} />{label}</li>)}</ul>
      <Chart label="Modeled energy component means by policy"
        data={components
          .map(([key, name, color]) => ({ type: 'bar', name, orientation: 'h', y: Object.keys(benchmark.summary).map(name => policyNames[name]),
            x: Object.values(benchmark.summary).map(summary => summary[key].mean), marker: { color }, hovertemplate: '%{x:.2f} J<extra>%{fullData.name}</extra>' }))}
        layout={{ height: 302, barmode: 'stack', showlegend: false, margin: { t: 10, l: 115, b: 48, r: 20 },
          yaxis: { autorange: 'reversed', showgrid: false }, xaxis: { title: { text: 'Modeled energy (J)' } } }} />
      <div className="table-wrap"><table><thead><tr><th scope="col">Policy</th><th scope="col">Total J</th>
        <th scope="col">Mobile J</th><th scope="col">Remote J</th><th scope="col">J / submitted</th><th scope="col">J / completed</th><th scope="col">J / on-time</th></tr></thead><tbody>
        {Object.entries(benchmark.summary).map(([name, row]) => <tr key={name}>
          <td>{policyNames[name]}</td>{['total_j', 'device_j', 'remote_compute_j', 'mean_j_per_submitted', 'j_per_completed', 'j_per_on_time_completed']
            .map(key => <td key={key}>{number(row[key].mean)}</td>)}
        </tr>)}
      </tbody></table></div>
      <p className="metadata">Each ratio divides all attributable run energy by the indicated task count, including energy spent on unsuccessful work. Table ratios are means of run-level ratios.</p>
      <Evidence data={benchmark.power_w} label="Frozen study power assumptions (W)" />
    </Panel>}
    {!benchmark && !result && <Empty title="No energy results available"><span>Complete a simulation or configure the EP-015 benchmark.</span></Empty>}
  </div>
}

const trainingMetrics = [
  { key: 'reward', label: 'Episode reward', color: '#d2b47f' },
  { key: 'mean_loss', label: 'Mean optimizer loss', color: '#bc8864' },
  { key: 'epsilon_end', label: 'End-of-episode epsilon', color: '#8eaa91' },
] as const

export function TrainingView() {
  const index = useResource<Record<string, Identity>>('/artifacts/training')
  const benchmark = useResource<Benchmark>('/artifacts/benchmark')
  const [selected, setSelected] = useState('')
  const [measure, setMeasure] = useState<string>(trainingMetrics[0].key)
  const names = Object.keys(index?.data ?? {})
  const optimized = benchmark?.data?.optimized
  const preferred = names.find(name => optimized && index?.data?.[name].candidate === optimized)
  const current = names.includes(selected) ? selected : preferred ?? names[0]
  const report = useResource<Training>(current ? `/artifacts/training/${encodeURIComponent(current)}` : null)
  const training = report?.data
  if (!index) return <Notice>Loading training reports…</Notice>
  if (index.error) return <Notice error>{index.error}</Notice>
  if (!names.length) return <Empty title="Training reports unavailable">Configure the validated EP-015 export directory.</Empty>
  const metric = trainingMetrics.find(item => item.key === measure) ?? trainingMetrics[0]
  const raw = training?.episodes.map(row => row[metric.key]) ?? []
  const window = 20
  const validations = [
    { label: 'Before training', rows: training?.validation_before ?? [], color: '#99958b' },
    { label: 'After training', rows: training?.validation_after ?? [], color: '#d2b47f' },
  ]
  return <div className="stack">
    <div className="toolbar">
      <div className="field"><label htmlFor="report-select">Model report</label><select id="report-select" value={current} onChange={event => setSelected(event.target.value)}>
        {names.map(id => <option key={id}>{id}</option>)}
      </select></div>
      <div className="field"><label htmlFor="training-measure">Training metric</label><select id="training-measure" value={measure} onChange={event => setMeasure(event.target.value)}>
        {trainingMetrics.map(item => <option key={item.key} value={item.key}>{item.label}</option>)}
      </select></div>
    </div>
    {!report && <Notice>Loading metrics…</Notice>}
    {report?.error && <Notice error>{report.error}</Notice>}
    {training && <>
      <div className="kpis">
        <KPI label="Episodes" value={number(training.episodes.length)} detail={training.candidate} />
        <KPI label="Environment steps" value={number(training.environment_steps)} detail="Arrival decisions" />
        <KPI label="Optimizer updates" value={number(training.optimizer_updates)} detail={`Learner seed ${training.learner_seed}`} />
        <KPI label="Training wall time" value={`${number(training.wall_seconds)} s`} detail="Includes validation passes" />
      </div>
      <div className="split explorer-split">
        <Panel title="Episode history" subtitle={metric.label}>
          <Chart label={`Recorded ${metric.label.toLowerCase()} by episode`} explore
            data={[{ type: 'scatter', mode: 'lines', name: metric.label,
              x: training.episodes.map((_, episode) => episode + 1), y: raw,
              line: { color: metric.color, width: 1 }, opacity: .44, connectgaps: false,
              hovertemplate: 'Episode %{x} · %{y:.4f}<extra>Recorded</extra>' },
              { type: 'scatter', mode: 'lines', name: `${window}-episode trailing mean`,
                x: training.episodes.map((_, episode) => episode + 1), y: rollingMean(raw, window),
                line: { color: metric.color, width: 2.1 }, connectgaps: false,
                hovertemplate: 'Episode %{x} · %{y:.4f}<extra>Trailing mean</extra>' }]}
            layout={{ height: 300, margin: { t: 36, l: 59, b: 49, r: 22 }, xaxis: { title: { text: 'Training episode' }, gridcolor: grid },
              yaxis: { title: { text: metric.label } } }} />
          <p className="metadata">The trailing mean uses observed values in the preceding 20-episode window, including the current episode. Loss remains blank when the current episode has no update.</p>
        </Panel>
        <Panel title="Model identity" subtitle="Frozen EP-015 selection">
          <dl className="inspector-list">
            <div><dt>Candidate</dt><dd>{training.candidate}</dd></div>
            <div><dt>Learner seed</dt><dd>{training.learner_seed}</dd></div>
            <div><dt>Study role</dt><dd>{benchmark?.data?.optimized === training.candidate ? 'Validation-selected DQN' :
              benchmark?.data?.reference === training.candidate ? 'Reference DQN' : 'Unavailable'}</dd></div>
          </dl>
          <p className="metadata">Checkpoint SHA-256</p><code className="code-tag">{training.checkpoint_sha256}</code>
          <Evidence data={{ configuration: training.configuration, provenance: training.provenance,
            report_sha256: training.report_sha256 }} label="Parameters and provenance" />
        </Panel>
      </div>
      <Panel title="Validation checkpoints" subtitle="Paired greedy rewards before and after training, by recorded seed">
        {validations.some(item => item.rows.length) ? <>
          <Chart label="Validation reward before and after training" data={validations.filter(item => item.rows.length).map(({ label, rows, color }) => ({
            type: 'scatter', name: label, mode: 'markers', x: rows.map(row => String(row.seed)), y: rows.map(row => row.reward),
            marker: { color, size: 9, symbol: label === 'Before training' ? 'circle-open' : 'diamond' }, hovertemplate: 'Seed %{x} · reward %{y:.3f}<extra>%{fullData.name}</extra>',
          }))} layout={{ height: 245, margin: { t: 28, l: 64, b: 48, r: 20 }, xaxis: { type: 'category', title: { text: 'Validation seed' } },
            yaxis: { title: { text: 'Reward' } } }} />
          <details><summary>Recorded validation metrics by seed</summary>
            <div className="table-wrap"><table><thead><tr><th>Checkpoint</th><th>Seed</th><th>Reward</th><th>Completion</th><th>Deadline misses</th></tr></thead>
              <tbody>{validations.flatMap(({ label, rows }) => rows.map(row => <tr key={`${label}-${row.seed}`}>
                <td>{label}</td><td>{row.seed}</td><td>{number(row.reward, 4)}</td><td>{percent(row.metrics.completion_rate)}</td>
                <td>{percent(row.metrics.deadline_miss_rate)}</td></tr>))}</tbody></table></div>
          </details>
        </> : <Empty title="Validation samples unavailable" />}
      </Panel>
    </>}
  </div>
}
