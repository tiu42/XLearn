import { useQuery } from '@tanstack/react-query'
import { createFileRoute, Outlet, useLocation } from '@tanstack/react-router'

import { AppShell, type NavItem } from '@/components/app/AppShell'
import { requireRole } from '@/features/auth/guards'
import { unreadCountQuery } from '@/features/notifications/api'

const NAV: NavItem[] = [
  { label: 'Trang chủ', icon: 'home', to: '/teach' },
  { label: 'Khóa học của tôi', icon: 'book', to: '/teach/courses' },
  { label: 'Kỳ thi', icon: 'exam', to: '/teach/exams' },
  { label: 'Báo cáo', icon: 'report', to: '/teach/reports' },
  // The learner space's page: instructors get notifications as learners do.
  { label: 'Thông báo', icon: 'bell', to: '/notifications' },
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
  // A lesson's address does not name its course.
  const inLesson = useLocation({ select: (l) => l.pathname.startsWith('/teach/lessons/') })
  // A course's report belongs to "Báo cáo" (Figma 351:19203).
  const inReport = useLocation({ select: (l) => /^\/teach\/courses\/[^/]+\/report/.test(l.pathname) })
  const unread = useQuery(unreadCountQuery()).data ?? 0
  const nav = NAV.map((item) => (item.to === '/notifications' ? { ...item, badge: unread } : item))
  return (
    <AppShell
      space="teach"
      nav={nav}
      activeTo={inReport ? '/teach/reports' : inLesson ? '/teach/courses' : undefined}
      me={me}
    >
      <Outlet />
    </AppShell>
  )
}
