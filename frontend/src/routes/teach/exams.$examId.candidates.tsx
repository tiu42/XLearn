import { createFileRoute } from '@tanstack/react-router'

import { loadExam } from '@/features/exam-authoring/api'
import { ExamSkeleton } from '@/features/exam-authoring/ExamPage'
import { CandidatesPage } from '@/features/exam-authoring/CandidatesPage'
import { parseExamCandidatesSearch } from '@/features/exam-authoring/search'

// SCR-I11 (UC-20), tab "Thí sinh".
export const Route = createFileRoute('/teach/exams/$examId/candidates')({
  validateSearch: parseExamCandidatesSearch,
  // The other tab stays on screen until this is there; the skeleton shows only after 1 s.
  loader: {
    staleReloadMode: 'blocking',
    handler: ({ context, params }) => loadExam(context.queryClient, params.examId),
  },
  preloadStaleTime: 0, // the queries know what is fresh
  pendingComponent: ExamSkeleton,
  component: ExamRoute,
})

function ExamRoute() {
  const { examId } = Route.useParams()
  const navigate = Route.useNavigate()
  return (
    <CandidatesPage
      key={examId}
      examId={examId}
      search={Route.useSearch()}
      onSearchChange={(patch) =>
        void navigate({ search: (prev) => ({ ...prev, ...patch }), replace: true })
      }
    />
  )
}
