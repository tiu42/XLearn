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

test('an instructor opens the report of a course', async ({ page }) => {
  await signIn(page, 'instructor@x.internal')
  await expect(page).toHaveURL(/\/teach/)
  await page.getByRole('link', { name: 'Khóa học của tôi' }).first().click()
  await page.locator('main a[href*="/teach/courses/"]:not([href$="/new"])').first().click()
  await page
    .getByRole('navigation', { name: 'Các trang của khóa học' })
    .getByRole('link', { name: 'Báo cáo' })
    .click()
  await expect(page).toHaveURL(/\/teach\/courses\/[0-9a-f-]+\/report/)
})
