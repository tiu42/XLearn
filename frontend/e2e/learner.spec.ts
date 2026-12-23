import { expect, test } from '@playwright/test'

import { signIn } from './helpers.ts'

test('a learner signs in and opens their courses', async ({ page }) => {
  await signIn(page, 'learner@x.internal')
  await page.getByRole('link', { name: 'Khóa học của tôi' }).first().click()
  await expect(page.getByRole('heading', { name: 'Khóa học của tôi' })).toBeVisible()
  await expect(page).toHaveURL(/\/my-courses/)
})

// An unknown account: five wrong passwords would lock a seeded one for 15 minutes.
test('a wrong password is refused', async ({ page }) => {
  await page.goto('/login')
  await page.getByLabel('Email công ty').fill('khong-co-tai-khoan@x.internal')
  await page.getByLabel('Mật khẩu', { exact: true }).fill('not-the-password-123')
  await page.getByRole('button', { name: 'Đăng nhập' }).click()
  await expect(page.getByText('Email hoặc mật khẩu không đúng.')).toBeVisible()
})
