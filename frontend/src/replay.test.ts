import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import type { Snapshot, Result } from './api.ts'
import { phaseAt, replayActivity, replayFrames } from './replay.ts'
const snapshot: Snapshot = {
  task_id: 't', status: 'completed', deadline_outcome: 'met', failure_reason: null, assignment: null,
  upload_start_time_s: 1, upload_completion_time_s: 2, compute_queue_entry_time_s: 2,
  execution_start_time_s: 3, compute_completion_time_s: 4, download_start_time_s: 4,
  download_completion_time_s: 5, terminal_time_s: 5,
}
test('replay follows recorded half-open intervals and terminal equality', () => {
  assert.deepEqual([0,1,2,3,4,5].map(time => phaseAt(snapshot,1,time)), ['Awaiting arrival','Upload','Queue','Compute','Download','Completed'])
})
test('expired transfer stops at terminal boundary; zero duration queue is not active', () => {
  const expired = {...snapshot,status:'expired',upload_completion_time_s:null,terminal_time_s:1.5,compute_queue_entry_time_s:null,execution_start_time_s:null,compute_completion_time_s:null,download_start_time_s:null,download_completion_time_s:null}
  assert.equal(phaseAt(expired,1,1.25),'Upload')
  assert.equal(phaseAt(expired,1,1.5),'Expired')
  assert.equal(phaseAt({...snapshot,execution_start_time_s:2},1,2),'Compute')
  assert.equal(phaseAt(snapshot,undefined,2),'Unrecorded')
})
test('recorded boundaries are sorted and deduplicated', () => {
  const result = { scenario:{tasks:[{arrival_time_s:1}]}, simulation:{tasks:[snapshot]} } as unknown as Result
  assert.deepEqual(replayFrames(result),[0,1,2,3,4,5])
})

test('the bundled recording conserves capacity and attributes transfers to direct routes', () => {
  const { scenario, tasks } = JSON.parse(readFileSync(new URL('../public/evidence/remote-demo.json', import.meta.url), 'utf8'))
  const recording = { scenario, simulation: { tasks } }
  const frames = replayFrames(recording)
  assert.equal(frames[0], 0)
  assert.equal(frames.at(-1), 6.5)
  const observations = frames.map(time => replayActivity(recording, time))
  assert.equal(observations[0].nodes.find(node => node.key === 'local/a')?.reserved, 50)
  assert(observations.some(({ routes }) => routes.some(route => route.uploads > 0)))
  assert(observations.some(({ routes }) => routes.some(route => route.downloads > 0)))
  for (const { nodes, routes } of observations) {
    assert(nodes.every(node => node.reserved != null && node.reserved >= 0 && node.reserved <= node.capacity))
    assert(routes.every(({ key }) => key.origin_device_id === 'a'))
  }
  const final = observations.at(-1)!
  assert(final.rows.every(row => row.phase === 'Completed'))
  assert(final.nodes.every(node => node.reserved === 0 && node.queued === 0))
  assert(final.routes.every(route => route.downloads === 0 && route.uploads === 0))
})
