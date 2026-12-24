import { useQuery } from '@tanstack/react-query'
import { createFileRoute, Outlet, useParams } from '@tanstack/react-router'

import { AppShell, type NavItem } from '@/components/app/AppShell'
import { PageScrollbar } from '@/components/app/ScrollArea'
import { requireUser } from '@/features/auth/guards'
import { courseDetailQuery } from '@/features/catalog/api'
import { membership } from '@/features/catalog/course-detail/outline'
import { unreadCountQuery } from '@/features/notifications/api'
import { useProgressSync } from '@/features/lesson/progress-sync'

// Order and icons from Figma 318:17170.
const NAV: NavItem[] = [
  { label: 'Trang chủ', icon: 'home', to: '/' },
  { label: 'Danh mục khóa học', icon: 'library', to: '/courses' },
  { label: 'Khóa học của tôi', icon: 'myCourses', to: '/my-courses' },
  { label: 'Kỳ thi', icon: 'exam', to: '/exams' },
  { label: 'Chứng chỉ', icon: 'certificate', to: '/certificates' },
  // Not in Figma's sidebar (22/12/2026): the bell of 4.x's top bar, which is not built.
  { label: 'Thông báo', icon: 'bell', to: '/notifications' },
]

// Pathless layout of the Learning space: every signed-in user (LEARNER is implicit).
// Exam and quiz attempt routes will use a layout without the AI panel (10.2).
export const Route = createFileRoute('/_learner')({
  beforeLoad: ({ context, location }) => ({ me: requireUser(context.me, location.href) }),
  component: LearnerLayout,
})

/**
 * A course page belongs to "Khóa học của tôi" once joined, else to the catalog, as its
 * breadcrumb says. null while unknown: better no highlight than the wrong one.
 */
function useActiveNav(): NavItem['to'] | null {
  const { slug } = useParams({ strict: false })
  const { data, isPending } = useQuery({
    ...courseDetailQuery(slug ?? ''),
    enabled: slug !== undefined,
  })
  if (slug === undefined) return undefined
  if (data) return membership(data) ? '/my-courses' : '/courses'
  return isPending ? null : '/courses'
}

function LearnerLayout() {
  const activeTo = useActiveNav()
  const { me } = Route.useRouteContext()
  useProgressSync(me.id)
  const unread = useQuery(unreadCountQuery('LEARN')).data ?? 0
  const nav = NAV.map((item) => (item.to === '/notifications' ? { ...item, badge: unread } : item))
  return (
    <AppShell space="learn" nav={nav} activeTo={activeTo} me={me}>
      <Outlet />
      <PageScrollbar />
    </AppShell>
  )
}
