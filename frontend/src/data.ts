import type { Snapshot } from './api'

export const stageColors = {
  Upload: '#8eaa91', Queue: '#a59c8c', Compute: '#d2b47f', Download: '#bc8864',
}

export function stages(task: Snapshot) {
  const expired = task.status === 'expired'
  return ([
    ['Upload', task.upload_start_time_s, task.upload_completion_time_s],
    ['Queue', task.compute_queue_entry_time_s, task.execution_start_time_s],
    ['Compute', task.execution_start_time_s, task.compute_completion_time_s],
    ['Download', task.download_start_time_s, task.download_completion_time_s],
  ] as const).map(([label, start, finish]) => {
    const canceled = expired && start != null && finish == null && task.terminal_time_s != null
      && (label === 'Upload' || label === 'Queue')
    return { label, start, end: canceled ? task.terminal_time_s : finish, canceled }
  })
}

export function filterTasks(tasks: Snapshot[], query: string, outcome: string) {
  const needle = query.trim().toLowerCase()
  return tasks.filter(task => (!outcome || task.status === outcome)
    && task.task_id.toLowerCase().includes(needle))
}
