import { createFileRoute, useLocation } from '@tanstack/react-router'

import { EditCoursePage, type CourseCreated } from '@/features/authoring/EditCoursePage'

declare module '@tanstack/react-router' {
  interface HistoryState {
    /** Set when coming from the creation form. */
    courseCreated?: CourseCreated
  }
}

// SCR-I03 Chỉnh sửa khóa học, information only (UC-15).
export const Route = createFileRoute('/teach/courses/$courseId/edit')({
  component: EditCourseRoute,
})

function EditCourseRoute() {
  const { courseId } = Route.useParams()
  const { me } = Route.useRouteContext()
  const created = useLocation({ select: (location) => location.state.courseCreated })
  return <EditCoursePage key={courseId} courseId={courseId} me={me} created={created} />
}
