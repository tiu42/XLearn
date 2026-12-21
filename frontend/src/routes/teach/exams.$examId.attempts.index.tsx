import { createFileRoute } from '@tanstack/react-router'

import { loadExam } from '@/features/exam-authoring/api'
import { AttemptsPage } from '@/features/exam-authoring/AttemptsPage'
import { ExamSkeleton } from '@/features/exam-authoring/ExamPage'
import { parseCandidatesSearch } from '@/features/exam-authoring/search'

// SCR-I12 (UC-20), tab "Bài làm & chấm".
export const Route = createFileRoute('/teach/exams/$examId/attempts/')({
  validateSearch: parseCandidatesSearch,
  loader: {
    staleReloadMode: 'blocking',
    handler: ({ context, params }) => loadExam(context.queryClient, params.examId),
  },
  preloadStaleTime: 0,
  pendingComponent: ExamSkeleton,
  component: AttemptsRoute,
})

function AttemptsRoute() {
  const { examId } = Route.useParams()
  const navigate = Route.useNavigate()
  return (
    <AttemptsPage
      key={examId}
      examId={examId}
      search={Route.useSearch()}
      onSearchChange={(patch) =>
        void navigate({ search: (prev) => ({ ...prev, ...patch }), replace: true })
      }
    />
  )
}
