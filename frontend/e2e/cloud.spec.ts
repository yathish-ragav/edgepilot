import { resolve } from 'node:path'
import { readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'

test.skip(process.env.CONSOLE_CLOUD_E2E !== '1', 'Requires the loopback cloud topology')
test.use({ ignoreHTTPSErrors: true, trace: 'off' })

test('visitor runs a preset and inspects browser-owned evidence', async ({ page, browser, baseURL }) => {
  const visualDir = process.env.CONSOLE_VISUAL_DIR
  if (visualDir) await page.setViewportSize({ width: 1440, height: 1000 })
  await page.goto('/workspace#overview')
  await expect(page.getByText('API ready')).toBeVisible()
  await expect(page.getByText('89.51%', { exact: true }).first()).toBeVisible()
  if (visualDir) await page.screenshot({ path: resolve(visualDir, 'visitor-overview.png'), fullPage: true, animations: 'disabled' })
  await page.getByRole('link', { name: 'Run Simulation' }).click()
  await expect(page.getByRole('button', { name: 'Custom JSON' })).toHaveCount(0)
  await page.getByLabel('Workload profile').selectOption('compute-heavy')
  await page.getByLabel('Tasks', { exact: true }).fill('32')
  await page.getByLabel('Offloading policy').selectOption('optimized_dqn')
  const submitted = page.waitForResponse(response => response.url().endsWith('/api/v1/demo/runs'))
  await page.getByRole('button', { name: 'Run simulation' }).click()
  const response = await submitted
  expect(response.status()).toBe(202)
  expect(response.headers()['cache-control']).toContain('no-store')
  const { id } = await response.json() as { id: string }
  await expect(page.getByRole('link', { name: 'Inspect infrastructure' })).toBeVisible()
  const cookie = (await page.context().cookies()).find(item => item.name === '__Host-edgepilot-demo')
  expect(cookie).toMatchObject({ httpOnly: true, secure: true, sameSite: 'Strict', path: '/' })
  const exportRequest = page.waitForResponse(result => result.url().endsWith(`/api/v1/demo/runs/${id}/result`))
  const exported = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Export JSON' }).click()
  expect((await exportRequest).status()).toBe(200)
  const download = await exported
  expect(download.suggestedFilename()).toBe(`edgepilot-${id}.json`)
  const bytes = JSON.parse(await readFile((await download.path())!, 'utf8'))
  expect(bytes.run.id).toBe(id)
  expect(bytes.run.policy).toBe('optimized_dqn')
  expect(bytes.simulation.metrics).toMatchObject({ submitted_tasks: 32, completed_tasks: 32, deadline_misses: 0 })
  test.info().annotations.push({ type: 'Local DQN wall time', description: `${bytes.run.wall_seconds} s` })
  if (visualDir) {
    await page.evaluate(() => window.scrollTo(0, 0))
    await page.screenshot({ path: resolve(visualDir, 'visitor-completed-dqn.png'), fullPage: true, animations: 'disabled' })
  }
  await page.getByRole('link', { name: 'Inspect infrastructure' }).click()
  await expect(page.getByRole('heading', { name: 'Infrastructure Explorer' })).toBeVisible()
  await page.getByRole('link', { name: 'Task Explorer' }).click()
  await expect(page.getByRole('searchbox', { name: 'Filter tasks' })).toBeVisible()
  await page.getByRole('link', { name: 'Replay experiment' }).click()
  await expect(page.getByRole('region', { name: 'Simulation replay' })).toBeVisible()
  await page.getByRole('button', { name: 'Last time boundary' }).click()
  await page.getByRole('link', { name: 'Energy Analysis' }).click()
  await expect(page.getByRole('img', { name: /Modeled energy/ }).locator('.plotly').first()).toBeVisible()
  await page.getByRole('link', { name: 'Experiment History' }).click()
  await expect(page.getByText('Operator access required')).toBeVisible()

  const stranger = await browser.newContext({ baseURL, ignoreHTTPSErrors: true })
  try {
    const other = await stranger.newPage()
    await other.goto(`/workspace?demo=1&run=${id}#execution`)
    await expect(other.getByText('Run was not found.')).toBeVisible()
    expect((await stranger.request.get('/api/v1/runs')).status()).toBe(401)
    expect((await stranger.request.get(`/api/v1/demo/runs/${id}/result`)).status()).toBe(404)
    expect((await stranger.request.get(`/api/v1/runs/${id}/result`)).status()).toBe(401)
    const forged = await stranger.request.post('/api/v1/demo/runs', {
      data: {}, headers: { Origin: 'https://invalid.example.test' },
    })
    expect(forged.status()).toBe(403)
    expect(forged.headers()['access-control-allow-origin']).toBeUndefined()
  } finally {
    await stranger.close()
  }
})

test('same-origin gateway forwards operator cookies and denies direct API access', async ({ page, request }) => {
  const backend = process.env.EDGEPILOT_BACKEND_URL!
  const direct = await request.post(`${backend}/api/v1/demo/runs`, {
    data: {},
    headers: { Origin: process.env.EDGEPILOT_PUBLIC_ORIGIN!, 'X-Forwarded-For': '127.0.0.1' },
  })
  expect(direct.status()).toBe(403)

  await page.goto('/#simulator')
  await page.getByText('Operator sign-in', { exact: true }).click()
  await page.getByLabel('Operator password').fill(
    (await readFile(process.env.CONSOLE_TEST_PASSWORD_FILE!, 'utf8')).trim(),
  )
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('button', { name: 'Custom JSON' })).toBeVisible()
  expect((await page.context().cookies()).find(cookie => cookie.name === '__Host-edgepilot')).toMatchObject({
    httpOnly: true, secure: true, sameSite: 'Strict', path: '/',
  })
  const privateHistory = await page.request.get('/api/v1/runs')
  expect(privateHistory.status()).toBe(200)
  expect(privateHistory.headers()['cache-control']).toContain('no-store')
  await page.getByRole('link', { name: 'Experiment History' }).click()
  await expect(page.getByText('Operator access required')).toHaveCount(0)
  await expect.poll(async () => (await request.get('/api/v1/runs')).status()).toBe(401)

  const sessionChecks: string[] = []
  page.on('request', request => {
    const path = new URL(request.url()).pathname
    if (path === '/api/v1/session' || path === '/api/v1/readiness') sessionChecks.push(path)
  })
  await page.evaluate(() => {
    Object.defineProperty(document, 'hidden', { configurable: true, value: true })
    document.dispatchEvent(new Event('visibilitychange'))
  })
  await page.waitForTimeout(5300)
  expect(sessionChecks).toEqual([])
  const resumed = page.waitForResponse(response => response.url().endsWith('/api/v1/session'))
  await page.evaluate(() => {
    Object.defineProperty(document, 'hidden', { configurable: true, value: false })
    document.dispatchEvent(new Event('visibilitychange'))
  })
  expect((await resumed).status()).toBe(200)
})
