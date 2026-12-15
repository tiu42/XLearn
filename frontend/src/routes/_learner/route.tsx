import { createFileRoute, Outlet } from '@tanstack/react-router'

import { AppShell, type NavItem } from '@/components/app/AppShell'
import { requireUser } from '@/features/auth/guards'

// Order and icons from Figma 318:17170.
const NAV: NavItem[] = [
  { label: 'Trang chủ', icon: 'home', to: '/' },
  { label: 'Danh mục khóa học', icon: 'library', to: '/courses' },
  { label: 'Khóa học của tôi', icon: 'myCourses', to: '/my-courses' },
  { label: 'Kỳ thi', icon: 'exam' },
  { label: 'Chứng chỉ', icon: 'certificate' },
]

// Pathless layout of the Learning space: every signed-in user (LEARNER is implicit).
// Exam and quiz attempt routes will use a layout without the AI panel (10.2).
export const Route = createFileRoute('/_learner')({
  beforeLoad: ({ context, location }) => ({ me: requireUser(context.me, location.href) }),
  component: LearnerLayout,
})

function LearnerLayout() {
  const { me } = Route.useRouteContext()
  return (
    <AppShell space="learn" nav={NAV} me={me}>
      <Outlet />
    </AppShell>
  )
}
