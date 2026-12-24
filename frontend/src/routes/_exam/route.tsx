import { createFileRoute, Outlet } from '@tanstack/react-router'

import { PageScrollbar } from '@/components/app/ScrollArea'
import { requireUser } from '@/features/auth/guards'

// Pathless layout of SCR-L11 Làm bài thi (UC-11; 10.2): full screen, no sidebar, no AI panel
// and no top bar of the app, in Safe Exam Browser or not. The page draws its own exam bar.
export const Route = createFileRoute('/_exam')({
  beforeLoad: ({ context, location }) => ({ me: requireUser(context.me, location.href) }),
  component: ExamLayout,
})

function ExamLayout() {
  return (
    <>
      <Outlet />
      <PageScrollbar />
    </>
  )
}
