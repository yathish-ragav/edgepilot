import { useEffect, useMemo, useState } from 'react'
import { Pause, Play, SkipBack, SkipForward, ChevronLeft, ChevronRight } from 'lucide-react'
import type { Result } from './api'
import { number, policyNames } from './api'
import { stages, stageColors } from './data'
import { phaseAt, replayFrames } from './replay'
import type { Phase } from './replay'
import { TopologyCanvas } from './Topology'

export function Replay({ result }: { result: Result }) {
  const frames = useMemo(() => replayFrames(result), [result])
  const [index, setIndex] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [selection, setSelection] = useState('')
  const [filter, setFilter] = useState('')
  const [chosen, setChosen] = useState('')
  const last = frames.length - 1
  const time = frames[Math.min(index, last)]
  const end = frames[last]
  useEffect(() => {
    if (!playing || index >= last) return
    const timer = window.setTimeout(() => {
      setIndex(current => Math.min(last, current + 1))
      if (index + 1 >= last) setPlaying(false)
    }, 450)
    return () => window.clearTimeout(timer)
  }, [playing, index, last])
  const origins = new Map(result.scenario.tasks.map(task => [task.task_id, task]))
  const rows = result.simulation.tasks.map(task => ({ task, origin: origins.get(task.task_id), phase: phaseAt(task, origins.get(task.task_id)?.arrival_time_s, time) }))
  const visible = rows.filter(({ task, phase }) => (!filter || phase === filter) && (!selection || (task.assignment && `${task.assignment.destination.kind}/${task.assignment.destination.instance_id}` === selection)))
  const inspected = visible.find(row => row.task.task_id === chosen) ?? visible[0]
  const count = (...phases: Phase[]) => rows.filter(row => phases.includes(row.phase)).length
  const nodeRows = result.scenario.destinations.map(({ destination, nominal_cpu_cycles_per_s }) => {
    const key = `${destination.kind}/${destination.instance_id}`
    const assigned = rows.filter(({ task }) => task.assignment && `${task.assignment.destination.kind}/${task.assignment.destination.instance_id}` === key)
    const computing = assigned.filter(row => row.phase === 'Compute')
    const reserved = computing.every(row => row.task.allocated_cpu_cycles_per_s != null) ? computing.reduce((sum,row) => sum + (row.task.allocated_cpu_cycles_per_s ?? 0), 0) : null
    return { key, capacity: nominal_cpu_cycles_per_s, reserved, queued: assigned.filter(row => row.phase === 'Queue').length, active: assigned.filter(row => row.phase === 'Compute').length, transfers: assigned.filter(row => row.phase === 'Upload' || row.phase === 'Download').length }
  })
  function seek(value: number) { setPlaying(false); setIndex(Math.max(0, Math.min(last, value))) }
  const scale = (value: number) => end > 0 ? Math.max(0, Math.min(100, value / end * 100)) : 0
  return <section className="replay-workspace" aria-label="Simulation replay">
    <header className="replay-header"><div><span className="eyebrow">Recorded execution / {result.run.id.slice(0, 8)}</span><h2>{result.scenario.scenario_id}</h2><p>{policyNames[result.run.policy] ?? result.run.policy} · {rows.length} tasks · {frames.length} recorded time boundaries</p></div><a className="button" href={`?run=${encodeURIComponent(result.run.id)}#execution`}>Task details ↗</a></header>
    <div className="replay-clock"><div><span>Virtual clock</span><strong>{number(time, 6)} <small>s</small></strong></div><div className="replay-transport"><div className="replay-buttons">
      <button className="button" onClick={() => seek(0)} aria-label="First time boundary"><SkipBack size={16}/></button>
      <button className="button" onClick={() => seek(index - 1)} disabled={index === 0} aria-label="Previous time boundary"><ChevronLeft size={16}/></button>
      <button className="button primary" disabled={!last} onClick={() => { if (playing) setPlaying(false); else { if (index >= last) setIndex(0); setPlaying(true) } }} aria-label={playing ? 'Pause replay' : 'Play replay'}>{playing ? <Pause size={16}/> : <Play size={16}/>} {playing ? 'Pause' : 'Play'}</button>
      <button className="button" onClick={() => seek(index + 1)} disabled={index >= last} aria-label="Next time boundary"><ChevronRight size={16}/></button>
      <button className="button" onClick={() => seek(last)} aria-label="Last time boundary"><SkipForward size={16}/></button></div>
      <label htmlFor="replay-frame">Recorded boundary {index + 1} / {frames.length}<input id="replay-frame" type="range" min={0} max={last} step={1} value={index} disabled={!last} onChange={event => seek(Number(event.target.value))}/></label>
      <p className="metadata">Event-boundary playback, not real-time telemetry. Equal-time events are grouped; playback speed is illustrative.</p></div></div>
    <div className="replay-counts">{[['Not arrived',count('Awaiting arrival')],['Transferring',count('Upload','Download')],['Queued',count('Queue')],['Computing',count('Compute')],['Completed',count('Completed')],['Expired / rejected',count('Expired','Rejected')],['Unrecorded',count('Unrecorded')]].map(([label,value]) => <div key={label}><span>{label}</span><b>{value}</b></div>)}</div>
    <div className="replay-grid"><div className="replay-map"><header><h3>Execution fabric</h3><button className="text-button" onClick={() => setSelection('')}>All destinations</button></header><TopologyCanvas scenario={result.scenario} selected={selection} onSelect={key => setSelection(current => current === key ? '' : key)}/><div className="table-wrap"><table><thead><tr><th>Destination</th><th>Reserved / capacity (cycles/s)</th><th>Queued</th><th>Computing</th><th>Transfers</th></tr></thead><tbody>{nodeRows.map(node => <tr key={node.key}><td><button className="text-button" onClick={() => setSelection(node.key)}>{node.key}</button></td><td>{node.reserved == null ? "—" : `${number(node.reserved)} / ${number(node.capacity)}`}{node.reserved != null && <div className="resource-track"><i style={{width:`${Math.min(100, node.reserved / node.capacity * 100)}%`}}/></div>}</td><td>{node.queued}</td><td>{node.active}</td><td>{node.transfers}</td></tr>)}</tbody></table></div></div>
    <aside className="replay-inspector"><h3>Task inspection</h3>{inspected ? <><div className="replay-task-name">{inspected.task.task_id}</div><dl className="inspector-list"><div><dt>State at clock</dt><dd>{inspected.phase}</dd></div><div><dt>Origin</dt><dd>{inspected.origin?.device_id ?? '—'}</dd></div><div><dt>Recorded destination</dt><dd>{inspected.task.assignment ? `${inspected.task.assignment.destination.kind}/${inspected.task.assignment.destination.instance_id}` : '—'}</dd></div><div><dt>Recorded CPU tier</dt><dd>{inspected.task.assignment?.tier ?? '—'}</dd></div><div><dt>Recorded reservation</dt><dd>{inspected.task.reservation_id ?? "—"}</dd></div><div><dt>Recorded CPU grant</dt><dd>{number(inspected.task.allocated_cpu_cycles_per_s ?? null)} cycles/s</dd></div><div><dt>Deadline</dt><dd>{number(inspected.origin?.deadline_time_s ?? null, 6)} s</dd></div><div><dt>Final outcome</dt><dd>{inspected.task.status}</dd></div></dl><a className="button" href={`?run=${encodeURIComponent(result.run.id)}#execution?task=${encodeURIComponent(inspected.task.task_id)}`}>Full task evidence ↗</a></> : <p>No matching tasks.</p>}</aside></div>
    <section className="replay-ledger"><header><div><h3>Task execution ledger</h3><p>{visible.length} of {rows.length} tasks · full recorded intervals</p></div><label htmlFor="replay-filter">State at clock<select id="replay-filter" value={filter} onChange={event => setFilter(event.target.value)}><option value="">All states</option>{['Awaiting arrival','Upload','Queue','Compute','Download','Completed','Expired','Rejected','Unrecorded'].map(phase => <option key={phase}>{phase}</option>)}</select></label></header>
      <div className="trace-legend">{Object.entries(stageColors).map(([label,color]) => <span key={label}><i style={{ background: color }}/>{label}</span>)}<span>│ Clock</span><span>◇ Zero-duration stage</span></div>
      <div className="table-wrap replay-rows"><table><thead><tr><th>Task</th><th>State</th><th>Recorded stage intervals · 0–{number(end, 4)} s</th><th>Destination</th></tr></thead><tbody>{visible.map(({ task, phase }) => <tr key={task.task_id}><td><button className="text-button" aria-pressed={inspected?.task.task_id === task.task_id} onClick={() => setChosen(task.task_id)}>{task.task_id}</button></td><td>{phase}</td><td><div className="replay-track" role="img" aria-label={`${task.task_id}: ${stages(task).map(stage => `${stage.label} ${stage.start ?? 'unrecorded'} to ${stage.end ?? 'unrecorded'}`).join('; ')}`}>
        {stages(task).map(stage => stage.start != null && stage.end != null ? <span key={stage.label} className={stage.end === stage.start ? 'replay-zero' : 'replay-interval'} title={`${stage.label}: ${stage.start}–${stage.end} s${stage.canceled ? ' (canceled)' : ''}`} style={{left:`${scale(stage.start)}%`,width:stage.end === stage.start ? undefined : `${scale(stage.end)-scale(stage.start)}%`,background:stageColors[stage.label]}}/> : null)}<i className="replay-cursor" style={{left:`${scale(time)}%`}}/></div></td><td>{task.assignment?.destination.instance_id ?? '—'}</td></tr>)}</tbody></table></div></section>
    <p className="metadata">Replay reconstructs phases from persisted task snapshots. Destination counts reflect recorded assignments, not physical infrastructure or a complete simulator event log. Unrecorded intervals remain unknown.</p>
  </section>
}
