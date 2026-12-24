import { createFileRoute, Outlet } from '@tanstack/react-router'

import { AppShell, type NavItem } from '@/components/app/AppShell'
import { PageScrollbar } from '@/components/app/ScrollArea'
import { requireRole } from '@/features/auth/guards'

const NAV: NavItem[] = [
  { label: 'Tổng quan', icon: 'home', to: '/admin' },
  { label: 'Người dùng', icon: 'user', to: '/admin/users' },
  { label: 'Phòng ban', icon: 'building', to: '/admin/departments' },
  { label: 'Chức danh', icon: 'flag', to: '/admin/job-titles' },
  { label: 'Nhóm người dùng', icon: 'users', to: '/admin/groups' },
  { label: 'Chứng chỉ', icon: 'certificate', to: '/admin/certificates' },
  { label: 'Mẫu chứng chỉ', icon: 'certificate', to: '/admin/certificate-template' },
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
      <PageScrollbar />
    </AppShell>
  )
}
