import { createFileRoute, Outlet } from '@tanstack/react-router'

import { AppShell, type NavItem } from '@/components/app/AppShell'

// 4.3: Learner sidebar has 5 items.
const NAV: NavItem[] = [
  { label: 'Trang chủ', to: '/' },
  { label: 'Khóa học của tôi' },
  { label: 'Danh mục khóa học' },
  { label: 'Kỳ thi' },
  { label: 'Chứng chỉ' },
]

// Pathless layout of the Learning space. Exam and quiz attempt routes will use
// a layout without the AI panel (10.2).
export const Route = createFileRoute('/_learner')({
  component: () => (
    <AppShell space="learn" nav={NAV}>
      <Outlet />
    </AppShell>
  ),
})
