import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'

const hosted = process.env.CONSOLE_HOSTED_PASSWORD_FILE
test.skip(!hosted, 'Requires the isolated hosted HTTPS test stack')
test.use({ ignoreHTTPSErrors: true, trace: 'off' })

test('hosted visitor can read evidence and operator can run a private experiment', async ({ page, request, baseURL }) => {
  if (!hosted || !baseURL) throw new Error('Hosted verification configuration is missing')
  await page.goto('/#overview')
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible()
  if (process.env.CONSOLE_E2E_MISSING_ARTIFACTS === '1') {
    expect((await request.get('/api/v1/artifacts/benchmark')).status()).toBe(404)
  } else {
    await expect(page.getByText('89.51%', { exact: true }).first()).toBeVisible()
  }
  await page.goto('/#architecture')
  await expect(page.getByRole('row').filter({ hasText: 'ADR-015' })).toContainText('Accepted · EP-017 loopback scope')
  await expect(page.getByRole('link', { name: 'New simulation' })).toHaveCount(0)
  const demo = await request.get('/evidence/remote-demo.json')
  expect(demo.status()).toBe(200)
  expect((await demo.json()).tasks).toHaveLength(3)
  expect((await request.get('/api/v1/runs')).status()).toBe(401)
  expect((await request.post('/api/v1/runs', { data: {}, headers: { Origin: baseURL } })).status()).toBe(401)

  for (const width of [390, 1440, 1920]) {
    await page.setViewportSize({ width, height: 900 })
    const signIn = page.getByText('Operator sign-in', { exact: true })
    if (!(await page.getByLabel('Operator password').isVisible())) await signIn.click()
    await expect(page.getByLabel('Operator password')).toBeInViewport()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
  }
  await page.getByLabel('Operator password').fill(readFileSync(hosted, 'utf8').trim())
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('link', { name: 'New simulation' })).toBeVisible()
  await page.getByRole('link', { name: 'New simulation' }).click()
  const run = await page.evaluate(async () => {
    const response = await fetch('/api/v1/runs', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        policy: 'earliest-delivery', source: {
          workload: 'mixed', conditions: 'balanced', seed: 17, task_count: 12,
        },
      }),
    })
    if (!response.ok) throw new Error(`Submission failed: ${response.status}`)
    return await response.json() as { id: string }
  })
  await expect.poll(async () => page.evaluate(async (id) => {
    return (await fetch(`/api/v1/runs/${id}/result`)).status
  }, run.id)).toBe(200)
  expect((await request.get(`/api/v1/runs/${run.id}/result`)).status()).toBe(401)
  expect((await request.get(`/api/v1/runs/${run.id}`)).status()).toBe(401)
  const operatorCookie = (await page.context().cookies()).find(cookie => cookie.name === '__Host-edgepilot')
  if (!operatorCookie) throw new Error('Operator session cookie is missing')
  const menu = page.getByText('Operator session', { exact: true })
  if (!(await page.getByRole('button', { name: 'Sign out' }).isVisible())) await menu.click()
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByText('Operator access required')).toBeVisible()
  await expect.poll(async () => page.evaluate(async () => (await fetch('/api/v1/runs')).status)).toBe(401)
  const replay = await request.get(`/api/v1/runs/${run.id}/result`, {
    headers: { Cookie: `${operatorCookie.name}=${operatorCookie.value}` },
  })
  expect(replay.status()).toBe(401)
})
