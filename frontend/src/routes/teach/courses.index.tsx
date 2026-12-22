import { createFileRoute } from '@tanstack/react-router'

import { isTrainingManager } from '@/features/auth/api'
import { CourseListPage } from '@/features/authoring/CourseListPage'
import { parseAuthoringCoursesSearch } from '@/features/authoring/search'

// SCR-I02 Khóa học của tôi (UC-15).
export const Route = createFileRoute('/teach/courses/')({
  validateSearch: parseAuthoringCoursesSearch,
  component: CoursesRoute,
})

function CoursesRoute() {
  const navigate = Route.useNavigate()
  const { me } = Route.useRouteContext()
  return (
    <CourseListPage
      manager={isTrainingManager(me)}
      search={Route.useSearch()}
      onSearchChange={(patch) =>
        void navigate({ search: (prev) => ({ ...prev, ...patch }), replace: true })
      }
    />
  )
}
