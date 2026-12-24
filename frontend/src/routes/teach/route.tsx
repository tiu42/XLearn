import { useQuery } from '@tanstack/react-query'
import { createFileRoute, Outlet, useLocation } from '@tanstack/react-router'

import { AppShell, type NavItem } from '@/components/app/AppShell'
import { PageScrollbar } from '@/components/app/ScrollArea'
import { requireRole } from '@/features/auth/guards'
import { unreadCountQuery } from '@/features/notifications/api'

const NAV: NavItem[] = [
  { label: 'Trang chủ', icon: 'home', to: '/teach' },
  { label: 'Khóa học của tôi', icon: 'book', to: '/teach/courses' },
  { label: 'Kỳ thi', icon: 'exam', to: '/teach/exams' },
  { label: 'Thông báo', icon: 'bell', to: '/teach/notifications' },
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
  const unread = useQuery(unreadCountQuery('TEACH')).data ?? 0
  const nav = NAV.map((item) =>
    item.to === '/teach/notifications' ? { ...item, badge: unread } : item,
  )
  return (
    <AppShell
      space="teach"
      nav={nav}
      activeTo={inLesson ? '/teach/courses' : undefined}
      me={me}
    >
      <Outlet />
      <PageScrollbar />
    </AppShell>
  )
}
