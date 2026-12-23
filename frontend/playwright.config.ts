import { defineConfig, devices } from '@playwright/test'

// End-to-end specs against a running stack with seed data (`seed-dev`): the dev servers
// (pnpm dev + Core API) or the production compose. No webServer: starting the backend,
// database and object storage is outside what Playwright can do on its own.
//   XL_E2E_BASE_URL=http://localhost:5173 pnpm e2e
export default defineConfig({
  testDir: './e2e',
  fullyParallel: true,
  retries: 0,
  reporter: [['list']],
  use: {
    baseURL: process.env.XL_E2E_BASE_URL ?? 'http://localhost:5173',
    locale: 'vi-VN',
    timezoneId: 'Asia/Ho_Chi_Minh',
    trace: 'retain-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
})
