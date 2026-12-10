import assert from 'node:assert/strict'
import { test } from 'node:test'
import { visiblePolling } from './visiblePolling.ts'

test('resumes once when the tab returns during an in-flight check', async () => {
  const page = Object.assign(new EventTarget(), { hidden: false })
  const original = Object.getOwnPropertyDescriptor(globalThis, 'document')
  Object.defineProperty(globalThis, 'document', { configurable: true, value: page })
  const controller = new AbortController()
  const checks: ((delay?: number) => void)[] = []
  const stop = visiblePolling(() => new Promise(resolve => checks.push(resolve)), controller.signal)
  function show(visible: boolean) {
    page.hidden = !visible
    page.dispatchEvent(new Event('visibilitychange'))
  }

  try {
    assert.equal(checks.length, 1)
    show(false)
    show(true)
    show(false)
    show(true)
    assert.equal(checks.length, 1)
    checks[0]()
    await Promise.resolve()
    assert.equal(checks.length, 2)

    show(false)
    show(true)
    show(false)
    checks[1]()
    await Promise.resolve()
    assert.equal(checks.length, 2)
    show(true)
    assert.equal(checks.length, 3)

    show(false)
    show(true)
    stop()
    checks[2](0)
    await Promise.resolve()
    show(false)
    show(true)
    assert.equal(checks.length, 3)
  } finally {
    controller.abort()
    stop()
    if (original) Object.defineProperty(globalThis, 'document', original)
    else Reflect.deleteProperty(globalThis, 'document')
  }
})
