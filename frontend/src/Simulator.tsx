import { Code2, Play, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import type { FormEvent } from 'react'
import scenarioDemo from '../../configs/scenarios/remote-demo.json'
import { policyNames, post } from './api'
import type { Policy, Run, Scenario } from './api'
import { Evidence, Notice, Panel, useResource } from './components'

const workloadDescriptions: Record<string, string> = {
  mixed: 'A seeded mix of compute, transfer and deadline pressures.',
  'compute-heavy': 'Higher CPU work with relatively small input and output payloads.',
  'communication-heavy': 'Large payloads make transfer rates and propagation more influential.',
  'latency-sensitive': 'Short deadline budgets make queueing and transfer delays more consequential.',
}
const policyDescriptions: Record<string, string> = {
  explicit: 'Use the exact destination and CPU tier assigned to each task in the JSON.',
  'local-only': 'Run tasks on their local device using the Medium CPU tier.',
  'edge-only': 'Send tasks to an eligible edge destination using the Medium CPU tier.',
  'cloud-only': 'Send tasks to an eligible cloud destination using the Medium CPU tier.',
  'earliest-delivery': 'Select the destination and CPU tier with the earliest predicted delivery.',
  reference_dqn: 'Use the frozen reference DQN to select a destination and CPU tier.',
  optimized_dqn: 'Use the frozen DQN selected on validation evidence to choose a destination and CPU tier.',
}

export function Simulator({ onRun, onValidate, preview, demo, activeRun, visible }: {
  onRun: (id: string) => void
  onValidate: (scenario: Scenario | undefined) => void
  preview?: Scenario
  demo: boolean
  visible: boolean
  activeRun?: boolean
}) {
  const policies = useResource<Policy[]>(visible ? demo ? '/demo/policies' : '/policies' : null)
  const [mode, setMode] = useState<'generated' | 'json'>('generated')
  const [workload, setWorkload] = useState('mixed')
  const [conditions, setConditions] = useState('balanced')
  const [seed, setSeed] = useState('17')
  const [taskCount, setTaskCount] = useState('32')
  const [inferenceSeed, setInferenceSeed] = useState('0')
  const [policy, setPolicy] = useState('earliest-delivery')
  const [source, setSource] = useState(JSON.stringify(scenarioDemo, null, 2))
  const [pending, setPending] = useState<'validate' | 'run'>()
  const busy = pending != null
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  function invalidate() {
    setNotice('')
    setError('')
    onValidate(undefined)
  }

  function changeMode(next: typeof mode) {
    if (next === mode) return
    invalidate()
    setMode(next)
    setPolicy(next === 'json' ? 'explicit' : 'earliest-delivery')
    setError('')
    setNotice('')
  }

  function parseScenario() {
    try {
      return JSON.parse(source)
    } catch {
      throw new Error('The scenario could not be read. Check the JSON syntax and try again.')
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const validate = (event.nativeEvent as SubmitEvent).submitter?.getAttribute('value') === 'validate'
    setError('')
    setNotice('')
    setPending(validate ? 'validate' : 'run')
    try {
      const request = {
        policy, inference_seed: Number(inferenceSeed),
        source: mode === 'json' ? parseScenario() : { workload, conditions, seed: Number(seed), task_count: Number(taskCount) },
      }
      if (validate) {
        const effective = await post<{ scenario: Scenario }>(demo ? '/demo/validate' : '/scenarios/validate', request)
        onValidate(effective.scenario)
        setNotice(`Scenario validated. ${effective.scenario.tasks.length} tasks across ${effective.scenario.destinations.length} configured destinations.`)
      } else {
        const run = await post<Run>(demo ? '/demo/runs' : '/runs', request)
        onRun(run.id)
      }
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Request failed.')
    } finally {
      setPending(undefined)
    }
  }

  const selectedPolicy = policies?.data?.find(item => item.name === policy)
  return <div className="split lab-split"><Panel title="Scenario configuration" subtitle={demo ? "Choose a workload preset and decision policy." : "Generate a repeatable workload or edit the full v2 research scenario."}>
    <form className="form" onSubmit={submit} onChange={invalidate}>
      <fieldset className="lab-fields" disabled={busy}><legend>Choose the workload and conditions</legend>
      {!demo && <div className="switcher" aria-label="Scenario source">
        <button type="button" aria-pressed={mode === 'generated'} onClick={() => changeMode('generated')}><Play size={15} /> Seeded workload</button>
        <button type="button" aria-pressed={mode === 'json'} onClick={() => changeMode('json')}><Code2 size={16} /> Custom JSON</button>
      </div>}
      {mode === 'generated' ? <div className="form-grid">
        <div className="field"><label htmlFor="workload-profile">Workload profile</label><select id="workload-profile" aria-describedby="workload-help" value={workload} onChange={event => setWorkload(event.target.value)}>
          <option value="mixed">Mixed</option><option value="compute-heavy">Compute-heavy</option>
          <option value="communication-heavy">Communication-heavy</option><option value="latency-sensitive">Latency-sensitive</option>
        </select><small id="workload-help">{workloadDescriptions[workload]}</small></div>
        <div className="field"><label htmlFor="infrastructure-profile">Infrastructure</label><select id="infrastructure-profile" aria-describedby="infrastructure-help" value={conditions} onChange={event => setConditions(event.target.value)}>
          <option value="balanced">Balanced</option><option value="constrained">Constrained</option>
        </select><small id="infrastructure-help">{conditions === 'balanced'
          ? 'Higher compute capacities and faster directional links.'
          : 'Lower compute capacities and slower directional links.'}</small></div>
        <div className="field"><label htmlFor="workload-seed">Workload seed</label><input id="workload-seed" aria-describedby="seed-help" type="number" required min={0} max={4294967295} value={seed} onChange={event => setSeed(event.target.value)} /><small id="seed-help">Reuse the seed and preset to regenerate the same workload.</small></div>
        <div className="field"><label htmlFor="task-limit">Tasks</label><input id="task-limit" aria-describedby="task-limit-help" type="number" required min={1} max={demo ? 32 : 256} value={taskCount} onChange={event => setTaskCount(event.target.value)} /><small id="task-limit-help">1–{demo ? 32 : 256} tasks per experiment.</small></div>
      </div> : <label>Research scenario JSON<textarea rows={16} spellCheck={false} value={source}
        onChange={event => setSource(event.target.value)} required />
        <small>Configure destinations, directional links, tasks, and explicit tiers. For a policy-selected workload, remove each task’s destination and tier.</small>
      </label>}
      <h3 className="lab-policy-heading">Choose the decision policy</h3>
      <div className="form-grid">
        <div className="field"><label htmlFor="policy-select">Offloading policy</label><select id="policy-select" aria-describedby="policy-help" value={policy} onChange={event => setPolicy(event.target.value)}>
          {Object.entries(policyNames).filter(([name]) => mode === 'json' || name !== 'explicit').map(([name, label]) => {
            const unavailable = policies?.data?.find(item => item.name === name)?.available === false
            return <option key={name} value={name} disabled={unavailable}>{label}{unavailable ? ' (unavailable)' : ''}</option>
          })}
        </select></div>
        {policy.endsWith('_dqn') && <label>Inference seed<input type="number" min={0} max={4294967295}
          required value={inferenceSeed} onChange={event => setInferenceSeed(event.target.value)} /></label>}
      </div>
      <p className="metadata policy-description" id="policy-help">{policyDescriptions[policy]}</p>
      {selectedPolicy && <details><summary>Policy configuration</summary><pre>{JSON.stringify(selectedPolicy.configuration, null, 2)}</pre></details>}
      </fieldset>
      {policies?.error && <Notice error>{policies.error}</Notice>}
      {pending && <Notice>{pending === 'validate' ? 'Validating the effective scenario…' : 'Submitting the experiment…'}</Notice>}
      {error && <Notice error>{error}</Notice>}
      {notice && <Notice>{notice}</Notice>}
      <div className="actions">
        <button className="button" type="submit" value="validate" disabled={busy}><ShieldCheck size={17} /> {pending === 'validate' ? 'Validating…' : 'Validate scenario'}</button>
        <button className="button primary" type="submit" value="run" disabled={busy || !selectedPolicy?.available || (demo && activeRun)}><Play size={16} /> {pending === 'run' ? 'Submitting…' : demo && activeRun ? 'Experiment in progress' : 'Run simulation'}</button>
      </div>
    </form>
  </Panel>
  <aside className="stack lab-aside"><Panel title="Current configuration" subtitle={preview ? "Validated by the API" : "Draft inputs · validate to inspect the effective scenario"}>
    <dl className="inspector-list">
      <div><dt>Source</dt><dd>{mode === 'json' ? 'Research JSON v2' : 'Seeded generator'}</dd></div>
      <div><dt>Policy</dt><dd>{policyNames[policy]}</dd></div>
      {mode === 'generated' && <><div><dt>Workload seed</dt><dd>{seed}</dd></div><div><dt>Requested tasks</dt><dd>{taskCount}</dd></div></>}
      {preview && <><div><dt>Scenario</dt><dd>{preview.scenario_id}</dd></div><div><dt>Validated tasks</dt><dd>{preview.tasks.length}</dd></div>
        <div><dt>Destinations</dt><dd>{preview.destinations.length}</dd></div>
        <div><dt>Directional links</dt><dd>{preview.links.length}</dd></div></>}
    </dl>
    {preview ? <><a href="#topology">Inspect validated infrastructure</a><Evidence data={preview} label="Effective scenario JSON" /></>
      : <p className="metadata">Validate the configuration to inspect its effective topology.</p>}
  </Panel>
  {demo && <Panel title="Visitor access"><ul className="access-list">
    <li>One active run and up to three submissions per browser per rolling hour. Shared capacity can also delay admission.</li>
    <li>Open the run link in this browser for 24 hours after submission. Export a completed result to keep a copy.</li>
    <li>Custom scenarios and private experiment history require operator access.</li>
  </ul></Panel>}</aside>
  </div>
}
