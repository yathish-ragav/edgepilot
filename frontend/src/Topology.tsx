import { Cloud, Cpu, Network, Smartphone } from 'lucide-react'
import { useId, useState } from 'react'
import { number, percent } from './api'
import type { Destination, Result, Scenario } from './api'
import { Empty, Panel } from './components'

const kinds = ['local', 'edge', 'cloud'] as const
const icons = { local: Smartphone, edge: Cpu, cloud: Cloud }
const titles = { local: 'Local devices', edge: 'Edge compute', cloud: 'Cloud compute' }
const keyOf = (node: Destination) => `${node.kind}/${node.instance_id}`

export function TopologyCanvas({ scenario, selected, onSelect, compact = false }: {
  compact?: boolean; scenario: Scenario; selected?: string; onSelect?: (key: string) => void
}) {
  const markerId = useId()
  const lanes = kinds.map(kind => scenario.destinations.filter(item => item.destination.kind === kind))
  const spacing = compact ? 72 : 88
  const height = Math.max(compact ? 268 : 360, 112 + Math.max(...lanes.map(lane => lane.length)) * spacing)
  const points = Object.fromEntries(lanes.flatMap((lane, column) => lane.map(({ destination }, index) =>
    [keyOf(destination), { x: 6 + column * 33, y: (compact ? 112 : 148) + index * spacing }])))
  return <div className="graph-scroll">
    <div className={`topology-canvas ${compact ? 'graph-compact' : 'graph-explorer'}`} style={{ height }}>
      <svg className="graph-lines" viewBox={`0 0 1000 ${height}`} preserveAspectRatio="none" aria-hidden="true">
        <defs><marker id={markerId} viewBox="0 0 8 8" refX="6" refY="4" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M1 1l5 3-5 3" fill="none" stroke="context-stroke" strokeWidth="1.2" />
        </marker></defs>
        {scenario.links.map(({ key }) => {
          const origin = points[`local/${key.origin_device_id}`]
          const remote = points[keyOf(key.remote)]
          if (!origin || !remote) return null
          const start = origin.x * 10 + 241, end = remote.x * 10 - 8
          const x = (start + end) / 2
          const bend = key.remote.kind === 'cloud' ? Math.min(origin.y, remote.y) - 54 : undefined
          const active = selected === `local/${key.origin_device_id}` || selected === keyOf(key.remote)
          return <path markerStart={`url(#${markerId})`} markerEnd={`url(#${markerId})`} key={JSON.stringify(key)} d={`M${start},${origin.y + 1} C${x},${bend ?? origin.y + 1} ${x},${bend ?? remote.y + 1} ${end},${remote.y + 1}`}
            className={`graph-route ${key.remote.kind} ${active ? 'route-active' : ''}`} />
        })}
      </svg>
      {lanes.map((lane, column) => <div key={kinds[column]}>
        <span className="graph-label" style={{ left: `${6 + column * 33}%` }}>{titles[kinds[column]]}</span>
        {lane.map(({ destination, nominal_cpu_cycles_per_s: capacity }) => {
          const id = keyOf(destination)
          const point = points[id]
          const Icon = icons[destination.kind]
          const contents = <><Icon size={17} aria-hidden="true" /><span><strong>{destination.instance_id}</strong><small>{number(capacity)} cycles/s</small></span></>
          const props = { className: `graph-node ${destination.kind}`, style: { left: `${point.x}%`, top: point.y } }
          return onSelect
            ? <button {...props} key={id} aria-label={`${destination.kind} ${destination.instance_id}`} aria-pressed={selected === id} onClick={() => onSelect(id)}>{contents}</button>
            : <div {...props} key={id}>{contents}</div>
        })}
      </div>)}
    </div>
  </div>
}

export function Infrastructure({ scenario, result }: { scenario?: Scenario; result?: Result }) {
  const [selection, setSelection] = useState('')
  if (!scenario) return <Empty title="Select an effective scenario"><a href="#simulator">Open Simulation Lab</a> or <a href="#history">choose a persisted experiment</a>.</Empty>
  const selected = scenario.destinations.find(item => keyOf(item.destination) === selection) ?? scenario.destinations[0]
  if (!selected) return <Empty title="No configured destinations"/>
  const destination = selected.destination
  const links = scenario.links.filter(({ key }) => destination.kind === 'local'
    ? key.origin_device_id === destination.instance_id : keyOf(key.remote) === keyOf(destination))
  const routes = result && result.scenario.scenario_id === scenario.scenario_id ? result.simulation.tasks.filter(task => {
    const origin = scenario.tasks.find(item => item.task_id === task.task_id)?.device_id
    return task.assignment && (destination.kind === 'local' ? origin === destination.instance_id : keyOf(task.assignment.destination) === keyOf(destination))
  }) : undefined
  return <div className="stack">
    <div className="split explorer-split">
      <Panel title="Effective topology" subtitle={`${scenario.scenario_id} · ${scenario.destinations.length} nodes · ${scenario.links.length} configured routes`}>
        <TopologyCanvas scenario={scenario} selected={keyOf(destination)} onSelect={setSelection} />
        <p className="metadata"><Network size={14} aria-hidden="true" /> Arrowheads show configured upload and download directions. Select a node to inspect its links.</p>
      </Panel>
      <Panel title="Node inspector" subtitle={titles[destination.kind]}>
        <div className={`node-heading ${destination.kind}`}>{destination.instance_id}</div>
        <dl className="inspector-list"><div><dt>Nominal capacity</dt><dd>{number(selected.nominal_cpu_cycles_per_s)} cycles/s</dd></div>
          <div><dt>Configured routes</dt><dd>{links.length}</dd></div>
          <div><dt>Assigned tasks</dt><dd>{routes?.length ?? 'Unavailable'}</dd></div>
          <div><dt>CPU utilization over run</dt><dd>{percent(result?.simulation.metrics.destinations.find(item =>
            keyOf(item.destination) === keyOf(destination))?.cpu_utilization ?? null)}</dd></div></dl>
        {routes && routes.length > 0 && <details><summary>Assigned task routes</summary><ul className="route-list">{routes.map(task =>
          <li key={task.task_id}><a href={`?run=${encodeURIComponent(result?.run.id ?? '')}#execution?task=${encodeURIComponent(task.task_id)}`}>{task.task_id}</a><span>{task.assignment?.destination.kind} / {task.assignment?.destination.instance_id}</span></li>)}</ul></details>}
      </Panel>
    </div>
    <Panel title="Directional links" subtitle="Rates and one-way propagation for the selected node">
      {links.length ? <div className="table-wrap"><table><thead><tr><th>Origin → remote</th><th>Upload</th><th>Download</th></tr></thead>
        <tbody>{links.map(({ key, upload, download }) => <tr key={JSON.stringify(key)}><td>{key.origin_device_id} → {key.remote.instance_id}</td>
          <td>{number(upload.rate_bits_per_s)} bits/s · {number(upload.propagation_delay_s, 6)} s</td>
          <td>{number(download.rate_bits_per_s)} bits/s · {number(download.propagation_delay_s, 6)} s</td></tr>)}</tbody>
      </table></div> : <Empty title="No routes for this node" />}
    </Panel>
  </div>
}
