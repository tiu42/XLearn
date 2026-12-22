import { createFileRoute } from '@tanstack/react-router'

import { courseSummaryQuery } from '@/features/learners/api'
import { loadQuestions } from '@/features/question-bank/api'
import { QuestionBankPage } from '@/features/question-bank/QuestionBankPage'
import { QuestionTableSkeleton } from '@/features/question-bank/QuestionTable'
import { parseQuestionsSearch } from '@/features/question-bank/search'

// UC-19: the question bank of a course.
export const Route = createFileRoute('/teach/courses/$courseId/questions/')({
  validateSearch: parseQuestionsSearch,
  // The other tab stays on screen until this is there; the skeleton shows only after 1 s.
  loader: {
    staleReloadMode: 'blocking',
    handler: async ({ context: { queryClient }, params: { courseId }, location }) => {
      await Promise.all([
        queryClient.prefetchQuery(courseSummaryQuery(courseId)),
        loadQuestions(
          queryClient,
          { kind: 'course', id: courseId },
          parseQuestionsSearch(location.search),
        ),
      ])
    },
  },
  preloadStaleTime: 0, // the queries know what is fresh
  pendingComponent: QuestionTableSkeleton,
  component: QuestionsRoute,
})

function QuestionsRoute() {
  const { courseId } = Route.useParams()
  const navigate = Route.useNavigate()
  return (
    <QuestionBankPage
      key={courseId}
      courseId={courseId}
      search={Route.useSearch()}
      onSearchChange={(patch) =>
        void navigate({ search: (prev) => ({ ...prev, ...patch }), replace: true })
      }
    />
  )
}
