import { createFileRoute, useLocation } from '@tanstack/react-router'

import { loadCourseForm } from '@/features/authoring/api'
import {
  EditCoursePage,
  EditCourseSkeleton,
  type CourseCreated,
} from '@/features/authoring/EditCoursePage'

declare module '@tanstack/react-router' {
  interface HistoryState {
    /** Set when coming from the creation form. */
    courseCreated?: CourseCreated
  }
}

// SCR-I03 Chỉnh sửa khóa học, information only (UC-15).
export const Route = createFileRoute('/teach/courses/$courseId/edit')({
  // The other tab stays on screen until this is there; the skeleton shows only after 1 s.
  loader: {
    staleReloadMode: 'blocking',
    handler: ({ context, params }) => loadCourseForm(context.queryClient, params.courseId),
  },
  preloadStaleTime: 0, // the queries know what is fresh
  pendingComponent: EditCourseSkeleton,
  component: EditCourseRoute,
})

function EditCourseRoute() {
  const { courseId } = Route.useParams()
  const { me } = Route.useRouteContext()
  const created = useLocation({ select: (location) => location.state.courseCreated })
  return <EditCoursePage key={courseId} courseId={courseId} me={me} created={created} />
}
