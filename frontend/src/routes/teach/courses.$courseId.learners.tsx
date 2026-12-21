import { createFileRoute } from '@tanstack/react-router'

import { LearnersPage } from '@/features/learners/LearnersPage'
import { parseLearnersSearch } from '@/features/learners/search'

// UC-15 step 7: the learners of a course.
export const Route = createFileRoute('/teach/courses/$courseId/learners')({
  validateSearch: parseLearnersSearch,
  component: LearnersRoute,
})

function LearnersRoute() {
  const { courseId } = Route.useParams()
  const navigate = Route.useNavigate()
  return (
    <LearnersPage
      key={courseId}
      courseId={courseId}
      search={Route.useSearch()}
      onSearchChange={(patch) =>
        void navigate({ search: (prev) => ({ ...prev, ...patch }), replace: true })
      }
    />
  )
}
