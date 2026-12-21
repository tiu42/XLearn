import { createFileRoute } from '@tanstack/react-router'

import { CreateCoursePage } from '@/features/authoring/CreateCoursePage'

// UC-15 step 1.
export const Route = createFileRoute('/teach/courses/new')({
  component: CreateCourseRoute,
})

function CreateCourseRoute() {
  const { me } = Route.useRouteContext()
  return <CreateCoursePage me={me} />
}
