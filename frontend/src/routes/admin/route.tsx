import { createFileRoute, Outlet } from '@tanstack/react-router'

import { AppShell, type NavItem } from '@/components/app/AppShell'

const NAV: NavItem[] = [
  { label: 'Tổng quan', to: '/admin' },
  { label: 'Người dùng' },
  { label: 'Tổ chức' },
  { label: 'Danh mục khóa học' },
  { label: 'Hệ thống' },
]

// TODO(UC-01): beforeLoad blocks users without the Admin role (10.2).
export const Route = createFileRoute('/admin')({
  component: () => (
    <AppShell space="admin" nav={NAV}>
      <Outlet />
    </AppShell>
  ),
})
