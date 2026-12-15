import { createFileRoute, Outlet } from '@tanstack/react-router'

import { AppShell, type NavItem } from '@/components/app/AppShell'
import { requireRole } from '@/features/auth/guards'

const NAV: NavItem[] = [
  { label: 'Tổng quan', icon: 'home', to: '/admin' },
  { label: 'Người dùng', icon: 'user' },
  { label: 'Phòng ban', icon: 'building' },
  { label: 'Chức danh', icon: 'flag' },
  { label: 'Nhóm người dùng', icon: 'users' },
  { label: 'Mẫu chứng chỉ', icon: 'certificate' },
  { label: 'Cấu hình AI', icon: 'sparkle' },
  { label: 'Nhật ký hoạt động', icon: 'document' },
  { label: 'Cài đặt hệ thống', icon: 'settings' },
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
