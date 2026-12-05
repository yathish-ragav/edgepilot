import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: 'e2e',
  timeout: 45_000,
  use: {
    baseURL: process.env.CONSOLE_E2E_URL ?? 'http://127.0.0.1:5173',
    launchOptions: { executablePath: process.env.CONSOLE_CHROMIUM_PATH },
    trace: 'retain-on-failure',
  },
})
