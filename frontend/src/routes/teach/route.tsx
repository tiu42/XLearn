import { createFileRoute, Outlet } from '@tanstack/react-router'

import { AppShell, type NavItem } from '@/components/app/AppShell'

const NAV: NavItem[] = [
  { label: 'Trang chủ', to: '/teach' },
  { label: 'Khóa học phụ trách' },
  { label: 'Ngân hàng câu hỏi' },
  { label: 'Kỳ thi' },
  { label: 'Báo cáo' },
]

// TODO(UC-01): beforeLoad blocks users without the Instructor role (10.2).
export const Route = createFileRoute('/teach')({
  component: () => (
    <AppShell space="teach" nav={NAV}>
      <Outlet />
    </AppShell>
  ),
})
