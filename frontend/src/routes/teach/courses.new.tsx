import { createFileRoute, redirect } from '@tanstack/react-router'

import { isTrainingManager } from '@/features/auth/api'
import { CreateCoursePage } from '@/features/authoring/CreateCoursePage'

// UC-15 step 1, for a training manager (22/12/2026).
export const Route = createFileRoute('/teach/courses/new')({
  beforeLoad: ({ context }) => {
    if (!isTrainingManager(context.me)) throw redirect({ to: '/teach/courses' })
  },
  component: CreateCourseRoute,
})

function CreateCourseRoute() {
  const { me } = Route.useRouteContext()
  return <CreateCoursePage me={me} />
}
