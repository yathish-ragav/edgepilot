import type { Result, Snapshot } from './api.ts'
import { stages } from './data.ts'

export type Phase = 'Awaiting arrival' | 'Upload' | 'Queue' | 'Compute' | 'Download' | 'Completed' | 'Expired' | 'Rejected' | 'Unrecorded'
export function phaseAt(task: Snapshot, arrival: number | undefined, time: number): Phase {
  if (arrival == null) return 'Unrecorded'
  if (time < arrival) return 'Awaiting arrival'
  if (task.terminal_time_s != null && time >= task.terminal_time_s) {
    if (task.status === 'completed') return 'Completed'
    if (task.status === 'expired') return 'Expired'
    if (task.status === 'rejected') return 'Rejected'
    return 'Unrecorded'
  }
  return stages(task).find(stage => stage.start != null && stage.end != null && time >= stage.start && time < stage.end)?.label ?? 'Unrecorded'
}
export function replayFrames(result: ReplayRecording) {
  const times = new Set<number>([0])
  for (const task of result.scenario.tasks) times.add(task.arrival_time_s)
  for (const task of result.simulation.tasks) {
    for (const stage of stages(task)) {
      if (stage.start != null) times.add(stage.start)
      if (stage.end != null) times.add(stage.end)
    }
    if (task.terminal_time_s != null) times.add(task.terminal_time_s)
  }
  return [...times].filter(time => Number.isFinite(time) && time >= 0).sort((a, b) => a - b)
}

export type ReplayRecording = { scenario: Result['scenario']; simulation: { tasks: Snapshot[] } }
export const destinationKey = (node: Result['scenario']['destinations'][number]['destination']) => `${node.kind}/${node.instance_id}`

export function replayActivity(recording: ReplayRecording, time: number) {
  const origins = new Map(recording.scenario.tasks.map(task => [task.task_id, task]))
  const rows = recording.simulation.tasks.map(task => {
    const origin = origins.get(task.task_id)
    return { task, origin, phase: phaseAt(task, origin?.arrival_time_s, time) }
  })
  const routes = recording.scenario.links.map(({ key }) => {
    const active = rows.filter(({ task, origin }) => task.assignment &&
      origin?.device_id === key.origin_device_id && destinationKey(task.assignment.destination) === destinationKey(key.remote))
    return {
      key,
      uploads: active.filter(row => row.phase === 'Upload').length,
      downloads: active.filter(row => row.phase === 'Download').length,
    }
  })
  const nodes = recording.scenario.destinations.map(({ destination, nominal_cpu_cycles_per_s: capacity }) => {
    const key = destinationKey(destination)
    const assigned = rows.filter(({ task }) => task.assignment && destinationKey(task.assignment.destination) === key)
    const computing = assigned.filter(row => row.phase === 'Compute')
    const reserved = computing.every(row => row.task.allocated_cpu_cycles_per_s != null)
      ? computing.reduce((sum, row) => sum + (row.task.allocated_cpu_cycles_per_s ?? 0), 0) : null
    return { key, capacity, reserved, computing: computing.length, queued: assigned.filter(row => row.phase === 'Queue').length }
  })
  return { rows, routes, nodes }
}

export type ReplayActivity = ReturnType<typeof replayActivity>
