import { createFileRoute } from '@tanstack/react-router'

import { loadLearners } from '@/features/learners/api'
import { LearnersPage } from '@/features/learners/LearnersPage'
import { LearnerTableSkeleton } from '@/features/learners/LearnerTable'
import { parseLearnersSearch } from '@/features/learners/search'

// UC-15 step 7: the learners of a course.
export const Route = createFileRoute('/teach/courses/$courseId/learners')({
  validateSearch: parseLearnersSearch,
  // The other tab stays on screen until this is there; the skeleton shows only after 1 s.
  loader: {
    staleReloadMode: 'blocking',
    handler: ({ context, params, location }) =>
      loadLearners(context.queryClient, params.courseId, parseLearnersSearch(location.search)),
  },
  preloadStaleTime: 0, // the queries know what is fresh
  pendingComponent: LearnerTableSkeleton,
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
