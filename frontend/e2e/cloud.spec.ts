import { readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'

test.skip(process.env.CONSOLE_CLOUD_E2E !== '1', 'Requires the loopback cloud topology')
test.use({ ignoreHTTPSErrors: true, trace: 'off' })

test('visitor runs a preset and inspects browser-owned evidence', async ({ page, browser, baseURL }) => {
  await page.goto('/workspace#overview')
  await expect(page.getByText('API ready')).toBeVisible()
  await expect(page.getByText('89.51%', { exact: true }).first()).toBeVisible()
  await page.getByRole('link', { name: 'Run Simulation' }).click()
  await expect(page.getByRole('button', { name: 'Custom JSON' })).toHaveCount(0)
  await page.getByLabel('Tasks', { exact: true }).fill('5')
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
})
