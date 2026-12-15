import { createFileRoute, Outlet } from '@tanstack/react-router'

import { AppShell, type NavItem } from '@/components/app/AppShell'
import { requireRole } from '@/features/auth/guards'

const NAV: NavItem[] = [
  { label: 'Tổng quan', to: '/admin' },
  { label: 'Người dùng' },
  { label: 'Tổ chức' },
  { label: 'Danh mục khóa học' },
  { label: 'Hệ thống' },
]

// Admin space: Admin only.
export const Route = createFileRoute('/admin')({
  beforeLoad: ({ context, location }) => ({
    me: requireRole(context.me, 'ADMIN', location.href),
  }),
  component: AdminLayout,
})

function AdminLayout() {
  const { me } = Route.useRouteContext()
  return (
    <AppShell space="admin" nav={NAV} me={me}>
      <Outlet />
    </AppShell>
  )
}
