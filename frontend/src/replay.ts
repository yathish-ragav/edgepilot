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
export function replayFrames(result: Result) {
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
