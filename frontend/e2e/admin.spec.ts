import { expect, test } from '@playwright/test'

import { signIn } from './helpers.ts'

test('an admin lands in the admin space and lists every certificate', async ({ page }) => {
  await signIn(page, 'admin@x.internal')
  await expect(page).toHaveURL(/\/admin/)
  await page.getByRole('link', { name: 'Chứng chỉ', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Chứng chỉ' })).toBeVisible()
  // A table with seed data, an empty state on a fresh database: the list region either way.
  await expect(page.getByRole('region', { name: 'Danh sách chứng chỉ' })).toBeVisible()
})

test('an instructor opens the reports of their courses', async ({ page }) => {
  await signIn(page, 'instructor@x.internal')
  await expect(page).toHaveURL(/\/teach/)
  await page.getByRole('link', { name: 'Báo cáo' }).first().click()
  await expect(page).toHaveURL(/\/teach\/reports/)
})
