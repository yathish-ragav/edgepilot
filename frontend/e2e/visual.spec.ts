import { resolve } from 'node:path'
import { expect, test } from '@playwright/test'
import scenario from '../../configs/scenarios/remote-demo.json' with { type: 'json' }

const views = [
  ['overview', 'Overview'], ['simulator', 'Simulation Lab'], ['topology', 'Infrastructure Explorer'],
  ['execution', 'Task Explorer'], ['policies', 'Policy Benchmarks'], ['training', 'Training Analytics'],
  ['energy', 'Energy Analysis'], ['history', 'Experiment History'], ['about', 'Research & About'],
  ['replay', 'Replay'], ['architecture','Architecture'],
] as const

for (const width of [1440, 768, 390]) {
  test(`inspect and capture rendered console at ${width}px`, async ({ page, request }) => {
    const directory = process.env.CONSOLE_VISUAL_DIR
    test.skip(!directory)
    test.setTimeout(90_000)
    await page.setViewportSize({ width, height: width < 500 ? 844 : 1000 })
    const submission = await request.post('/api/v1/runs', { data: { source: scenario, policy: 'explicit' } })
    expect(submission.status()).toBe(202)
    const run = await submission.json()
    await expect.poll(async () => (await request.get(`/api/v1/runs/${run.id}/result`)).status()).toBe(200)
    const errors: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    for (const [route, title] of views) {
      await page.goto(`/?run=${run.id}#${route}`)
      await expect(page.getByRole('heading', { name: title, exact: true })).toBeVisible()
      await expect(page.getByText('API ready')).toBeVisible()
      if (route === 'training') await expect(page.getByRole('img', { name: /Validation reward/ }).locator('.plotly')).toBeVisible()
      if (['execution', 'policies', 'energy'].includes(route)) {
        await expect(page.locator('.chart .plotly').first()).toBeVisible()
      }
      if (route === 'overview') await expect(page.getByRole('region', {name:'Held-out completion by policy'})).toBeVisible()
      if (route === 'architecture') await expect(page.getByText('ADR-014', {exact:true})).toBeVisible()
      if (route === 'replay') {
        await expect(page.getByRole('region', { name: 'Simulation replay' })).toBeVisible()
        await page.getByRole('button', { name: 'Next time boundary' }).click()
        await expect(page.getByRole('list', { name: 'Active transfers' })).toContainText('upload')
      }
      if (route === 'topology') {
        await page.getByRole('button', { name: 'edge e' }).click()
        await expect(page.getByRole('cell', { name: 'a → e' })).toBeVisible()
      }
      if (route === 'execution') {
        await page.getByLabel('Task', { exact: true }).selectOption('cloud-task')
        await expect(page.getByText('Terminal 6.5 s')).toBeVisible()
        await expect(page.getByRole('img', { name: /stages for cloud-task/ }).locator('.plotly')).toBeVisible()
      }
      if (route === 'history') {
        await page.getByRole('button', { name: `Preview ${run.id.slice(0, 8)}`, exact: true }).click()
        await expect(page.getByRole('region', { name: 'Run preview' })).toContainText('100.00%')
      }
      if (route === 'simulator') await expect(page.getByText('3 / 3 submitted')).toBeVisible()
      await page.evaluate(() => document.fonts.ready)
      expect(await page.evaluate(() => document.documentElement.scrollWidth), title).toBeLessThanOrEqual(width)
      await page.screenshot({ path: resolve(directory!, String(width), `${route}.png`), fullPage: true, animations: 'disabled' })
    }
    await page.goto('/?recording=bundled#replay')
    await expect(page.getByText('Bundled simulation recording')).toBeVisible()
    await expect(page.getByRole('list', { name: 'Active transfers' })).toContainText('upload')
    await page.screenshot({ path: resolve(directory!, String(width), 'bundled-replay.png'), fullPage: true, animations: 'disabled' })
    if (width === 390) {
      await page.getByLabel('Navigate to page').selectOption('simulator')
      await expect(page.getByRole('heading', { name: 'Simulation Lab' })).toBeVisible()
    }
    expect(errors).toEqual([])
  })
}
