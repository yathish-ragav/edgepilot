import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { number, percent } from './api.ts'
import type { Snapshot } from './api.ts'
import { filterTasks, stages } from './data.ts'

const expired: Snapshot = {
  task_id: 'a', status: 'expired', deadline_outcome: 'missed', failure_reason: null,
  assignment: null, compute_queue_entry_time_s: null, upload_start_time_s: 0,
  upload_completion_time_s: null, execution_start_time_s: null, compute_completion_time_s: null,
  download_start_time_s: null, download_completion_time_s: null, terminal_time_s: 1.25,
}

describe('research presentation', () => {
  it('distinguishes unavailable rates and measurements from zero', () => {
    assert.equal(percent(null), '—')
    assert.equal(percent(0), '0.00%')
    assert.equal(number(null), '—')
    assert.equal(number(0), '0')
  })

  it('uses the terminal snapshot boundary for a canceled transfer', () => {
    assert.deepEqual(stages(expired)[0], { label: 'Upload', start: 0, end: 1.25, canceled: true })
    assert.deepEqual(stages(expired)[2], { label: 'Compute', start: null, end: null, canceled: false })
  })

  it('preserves open and zero-duration stages', () => {
    const stagesFor = stages({ ...expired, status: 'running', upload_completion_time_s: 0, compute_queue_entry_time_s: 0 })
    assert.equal(stagesFor[0].end, 0)
    assert.equal(stagesFor[1].end, null)
    assert.equal(stagesFor[1].canceled, false)
  })

  it('combines identifier and outcome filters', () => {
    const tasks = [expired, { ...expired, task_id: 'ED-2', status: 'completed' }]
    assert.deepEqual(filterTasks(tasks, ' ed ', 'completed').map(task => task.task_id), ['ED-2'])
    assert.equal(filterTasks(tasks, 'ed', 'expired').length, 0)
  })
})
