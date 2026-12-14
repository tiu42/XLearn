import { createFileRoute, Outlet } from '@tanstack/react-router'

import { AppShell, type NavItem } from '@/components/app/AppShell'
import { requireRole } from '@/features/auth/guards'

const NAV: NavItem[] = [
  { label: 'Trang chủ', to: '/teach' },
  { label: 'Khóa học phụ trách' },
  { label: 'Ngân hàng câu hỏi' },
  { label: 'Kỳ thi' },
  { label: 'Báo cáo' },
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
