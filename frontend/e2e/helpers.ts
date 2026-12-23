import { expect, type Page } from '@playwright/test'

/** Password of every seeded account (`seed-dev`). */
export const SEED_PASSWORD = process.env.XL_E2E_PASSWORD ?? 'Hoc-tap-moi-ngay-2026'

export async function signIn(page: Page, email: string) {
  await page.goto('/login')
  await page.getByLabel('Email công ty').fill(email)
  await page.getByLabel('Mật khẩu', { exact: true }).fill(SEED_PASSWORD)
  await page.getByRole('button', { name: 'Đăng nhập' }).click()
  await expect(page).not.toHaveURL(/\/login/)
}
