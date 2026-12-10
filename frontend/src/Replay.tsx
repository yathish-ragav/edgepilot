import { useEffect, useMemo, useState } from 'react'
import { Pause, Play, SkipBack, SkipForward, ChevronLeft, ChevronRight } from 'lucide-react'
import { number, policyNames } from './api'
import { StageTrack } from './StageTrack'
import { stageColors } from './data'
import { destinationKey, replayActivity, replayFrames } from './replay'
import type { Phase, ReplayRecording } from './replay'
import { TopologyCanvas } from './Topology'

export function Replay({ result, runUrl, label, policy }: {
  result: ReplayRecording; runUrl?: string; label: string; policy: string
}) {
  const frames = useMemo(() => replayFrames(result), [result])
  const [index, setIndex] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(1)
  const [selection, setSelection] = useState('')
  const [filter, setFilter] = useState('')
  const [chosen, setChosen] = useState('')
  const last = frames.length - 1
  const time = frames[Math.min(index, last)]
  const end = frames[last]
  useEffect(() => {
    if (!playing || index >= last) return
    const timer = window.setTimeout(() => {
      if (document.hidden) { setPlaying(false); return }
      setIndex(current => Math.min(last, current + 1))
      if (index + 1 >= last) setPlaying(false)
    }, 450 / speed)
    return () => window.clearTimeout(timer)
  }, [playing, index, last, speed])
  const activity = useMemo(() => replayActivity(result, time), [result, time])
  const { rows, nodes } = activity
  const visible = rows.filter(({ task, origin, phase }) => (!filter || phase === filter) &&
    (!selection || selection === `local/${origin?.device_id}` ||
      (task.assignment && destinationKey(task.assignment.destination) === selection)))
  const inspected = visible.find(row => row.task.task_id === chosen) ?? visible[0]
  const count = (...phases: Phase[]) => rows.filter(row => phases.includes(row.phase)).length
  function seek(value: number) { setPlaying(false); setIndex(Math.max(0, Math.min(last, value))) }
  return <section className="replay-workspace" aria-label="Simulation replay">
    <header className="replay-header"><div><span className="eyebrow">{label}</span><h2>{result.scenario.scenario_id}</h2><p>{policyNames[policy] ?? policy} · {rows.length} tasks · {frames.length} recorded time boundaries</p></div>{runUrl ? <a className="button" href={`${runUrl}#execution`}>Task details</a> : <a className="button" href="/evidence/remote-demo.json" download>Download recording</a>}</header>
    <div className="replay-clock"><div><span>Virtual clock</span><strong>{number(time, 6)} <small>s</small></strong></div><div className="replay-transport"><div className="replay-buttons">
      <button className="button" onClick={() => seek(0)} aria-label="First time boundary"><SkipBack size={16}/></button>
      <button className="button" onClick={() => seek(index - 1)} disabled={index === 0} aria-label="Previous time boundary"><ChevronLeft size={16}/></button>
      <button className="button primary" disabled={!last} onClick={() => { if (playing) setPlaying(false); else { if (index >= last) setIndex(0); setPlaying(true) } }} aria-label={playing ? 'Pause replay' : 'Play replay'}>{playing ? <Pause size={16}/> : <Play size={16}/>} {playing ? 'Pause' : 'Play'}</button>
      <button className="button" onClick={() => seek(index + 1)} disabled={index >= last} aria-label="Next time boundary"><ChevronRight size={16}/></button>
      <button className="button" onClick={() => seek(last)} aria-label="Last time boundary"><SkipForward size={16}/></button>
      <select className="replay-speed" aria-label="Playback speed" value={speed} onChange={event => setSpeed(Number(event.target.value))}>
        {[0.5, 1, 2, 4].map(rate => <option key={rate} value={rate}>{rate}×</option>)}
      </select></div>
      <label htmlFor="replay-frame">Recorded boundary {index + 1} / {frames.length}<input id="replay-frame" type="range" min={0} max={last} step={1} value={index} disabled={!last} onChange={event => seek(Number(event.target.value))}/></label>
      <p className="metadata">Playback advances through recorded boundaries. Animated dashes show direction during an active transfer.</p></div></div>
    <div className="replay-counts">{[['Not arrived',count('Awaiting arrival')],['Transferring',count('Upload','Download')],['Queued',count('Queue')],['Computing',count('Compute')],['Completed',count('Completed')],['Expired / rejected',count('Expired','Rejected')],['Unrecorded',count('Unrecorded')]].map(([label,value]) => <div key={label}><span>{label}</span><b>{value}</b></div>)}</div>
    <div className="replay-grid"><div className="replay-map"><header><h3>Execution fabric</h3><button className="text-button" onClick={() => setSelection('')}>All destinations</button></header><TopologyCanvas scenario={result.scenario} activity={activity} selected={selection} onSelect={key => setSelection(current => current === key ? '' : key)}/>
    <ul className="route-activity" aria-label="Active transfers">{activity.routes.filter(route => route.uploads || route.downloads).map(({ key, uploads, downloads }) =>
      <li key={JSON.stringify(key)}>{key.origin_device_id} ↔ {key.remote.instance_id} · {uploads} upload / {downloads} download</li>)}
      {!activity.routes.some(route => route.uploads || route.downloads) && <li>No active transfers at this boundary</li>}
    </ul>
    <div className="node-resources">{nodes.map(node => <div key={node.key}>
      <button className="text-button" aria-pressed={selection === node.key} onClick={() => setSelection(node.key)}>{node.key}</button>
      <strong>{node.reserved == null ? 'Unknown' : number(node.reserved)} / {number(node.capacity)} <small>cycles/s reserved</small></strong>
      {node.reserved != null && <div className="resource-track"><i style={{width:`${Math.min(100, node.reserved / node.capacity * 100)}%`}}/></div>}
      <small>{node.computing} computing · {node.queued} queued</small>
    </div>)}</div></div>
    <aside className="replay-inspector"><h3>Task inspection</h3>{inspected ? <><div className="replay-task-name">{inspected.task.task_id}</div><dl className="inspector-list"><div><dt>State at clock</dt><dd>{inspected.phase}</dd></div><div><dt>Origin</dt><dd>{inspected.origin?.device_id ?? '—'}</dd></div><div><dt>Recorded destination</dt><dd>{inspected.task.assignment ? `${inspected.task.assignment.destination.kind}/${inspected.task.assignment.destination.instance_id}` : '—'}</dd></div><div><dt>Recorded CPU tier</dt><dd>{inspected.task.assignment?.tier ?? '—'}</dd></div><div><dt>Recorded reservation</dt><dd>{inspected.task.reservation_id ?? "—"}</dd></div><div><dt>Recorded CPU grant</dt><dd>{number(inspected.task.allocated_cpu_cycles_per_s ?? null)} cycles/s</dd></div><div><dt>Deadline</dt><dd>{number(inspected.origin?.deadline_time_s ?? null, 6)} s</dd></div><div><dt>Final outcome</dt><dd>{inspected.task.status}</dd></div></dl>{runUrl && <a className="button" href={`${runUrl}#execution?task=${encodeURIComponent(inspected.task.task_id)}`}>Full task evidence</a>}</> : <p>No matching tasks.</p>}</aside></div>
    <section className="replay-ledger"><header><div><h3>Task execution ledger</h3><p>{visible.length} of {rows.length} tasks · full recorded intervals</p></div><label htmlFor="replay-filter">State at clock<select id="replay-filter" value={filter} onChange={event => setFilter(event.target.value)}><option value="">All states</option>{['Awaiting arrival','Upload','Queue','Compute','Download','Completed','Expired','Rejected','Unrecorded'].map(phase => <option key={phase}>{phase}</option>)}</select></label></header>
      <div className="trace-legend">{Object.entries(stageColors).map(([label,color]) => <span key={label}><i style={{ background: color }}/>{label}</span>)}<span>│ Clock</span><span>◇ Zero-duration stage</span></div>
      <div className="table-wrap replay-rows"><table><thead><tr><th>Task</th><th>State</th><th>Recorded stage intervals · 0–{number(end, 4)} s</th><th>Destination</th></tr></thead><tbody>{visible.map(({ task, phase }) => <tr key={task.task_id}><td><button className="text-button" aria-pressed={inspected?.task.task_id === task.task_id} onClick={() => setChosen(task.task_id)}>{task.task_id}</button></td><td>{phase}</td><td><StageTrack task={task} end={end} time={time} /></td><td>{task.assignment?.destination.instance_id ?? '—'}</td></tr>)}</tbody></table></div></section>
    <p className="metadata">Task snapshots supply recorded phase boundaries and CPU grants. Unrecorded intervals remain unknown.</p>
  </section>
}
