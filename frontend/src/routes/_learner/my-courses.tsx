import { createFileRoute } from '@tanstack/react-router'

import { MyCoursesPage } from '@/features/progress/MyCoursesPage'
import { parseMyCoursesSearch } from '@/features/progress/search'

// SCR-L02 Khóa học của tôi.
export const Route = createFileRoute('/_learner/my-courses')({
  validateSearch: parseMyCoursesSearch,
  component: MyCoursesRoute,
})

function MyCoursesRoute() {
  const navigate = Route.useNavigate()
  return (
    <MyCoursesPage
      search={Route.useSearch()}
      onSearchChange={(patch) =>
        void navigate({ search: (prev) => ({ ...prev, ...patch }), replace: true })
      }
    />
  )
}
