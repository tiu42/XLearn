import { createFileRoute, Outlet } from '@tanstack/react-router'

import { AppShell, type NavItem } from '@/components/app/AppShell'
import { requireUser } from '@/features/auth/guards'

// 4.3: Learner sidebar has 5 items.
const NAV: NavItem[] = [
  { label: 'Trang chủ', to: '/' },
  { label: 'Khóa học của tôi' },
  { label: 'Danh mục khóa học' },
  { label: 'Kỳ thi' },
  { label: 'Chứng chỉ' },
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
