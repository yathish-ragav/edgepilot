import assert from 'node:assert/strict'
import { test } from 'node:test'
import { focusTimeRange, pointsDifference, rollingMean } from './researchPresentation.ts'

test('expresses differences between study rates in percentage points', () => {
  assert.equal(pointsDifference(0.8951, 0.8693), '+2.58 pp')
  assert.equal(pointsDifference(0.2375, 0.2661), '−2.86 pp')
  assert.equal(pointsDifference(null, 0.1), null)
})

test('trailing means respect elapsed episodes and missing observations', () => {
  assert.deepEqual(rollingMean([1, null, 5, 7, null], 3), [null, null, 3, 6, null])
})

test('task zoom retains a nonzero range for coincident and missing events', () => {
  assert.deepEqual(focusTimeRange([0, 0, null]), [0, .05])
  assert.deepEqual(focusTimeRange([10, 15, undefined]), [9.6, 15.4])
})
