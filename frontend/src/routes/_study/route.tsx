import { createFileRoute, Outlet } from '@tanstack/react-router'

import { PageScrollbar } from '@/components/app/ScrollArea'
import { requireUser } from '@/features/auth/guards'
import { useProgressSync } from '@/features/lesson/progress-sync'

// Pathless layout of the lesson pages: full screen, without the sidebar (Figma 318:18348).
export const Route = createFileRoute('/_study')({
  beforeLoad: ({ context, location }) => ({ me: requireUser(context.me, location.href) }),
  component: StudyLayout,
})

function StudyLayout() {
  const { me } = Route.useRouteContext()
  useProgressSync(me.id)
  return (
    <>
      <Outlet />
      <PageScrollbar />
    </>
  )
}
