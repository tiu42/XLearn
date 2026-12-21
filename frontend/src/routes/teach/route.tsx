import { createFileRoute, Outlet } from '@tanstack/react-router'

import { AppShell, type NavItem } from '@/components/app/AppShell'
import { requireRole } from '@/features/auth/guards'

const NAV: NavItem[] = [
  { label: 'Trang chủ', icon: 'home', to: '/teach' },
  { label: 'Khóa học của tôi', icon: 'book', to: '/teach/courses' },
  { label: 'Ngân hàng câu hỏi', icon: 'document' },
  { label: 'Kỳ thi', icon: 'exam' },
  { label: 'Báo cáo', icon: 'report' },
  { label: 'Thông báo', icon: 'bell' },
]

// Teaching space: Instructor (Admin passes too, 2.1).
export const Route = createFileRoute('/teach')({
  beforeLoad: ({ context, location }) => ({
    me: requireRole(context.me, 'INSTRUCTOR', location.href),
  }),
  component: TeachLayout,
})

function TeachLayout() {
  const { me } = Route.useRouteContext()
  return (
    <AppShell space="teach" nav={NAV} me={me}>
      <Outlet />
    </AppShell>
  )
}
