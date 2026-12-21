import { createFileRoute, Outlet, useLocation } from '@tanstack/react-router'

import { AppShell, type NavItem } from '@/components/app/AppShell'
import { requireRole } from '@/features/auth/guards'

const NAV: NavItem[] = [
  { label: 'Trang chủ', icon: 'home', to: '/teach' },
  { label: 'Khóa học của tôi', icon: 'book', to: '/teach/courses' },
  { label: 'Ngân hàng câu hỏi', icon: 'document', to: '/teach/question-bank' },
  { label: 'Kỳ thi', icon: 'exam', to: '/teach/exams' },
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
  // A lesson's address does not name its course.
  const inLesson = useLocation({ select: (l) => l.pathname.startsWith('/teach/lessons/') })
  return (
    <AppShell
      space="teach"
      nav={NAV}
      activeTo={inLesson ? '/teach/courses' : undefined}
      me={me}
    >
      <Outlet />
    </AppShell>
  )
}
