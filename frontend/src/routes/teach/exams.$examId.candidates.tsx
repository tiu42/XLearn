import { createFileRoute } from '@tanstack/react-router'

import { loadExam } from '@/features/exam-authoring/api'
import { ExamSkeleton } from '@/features/exam-authoring/ExamPage'
import { CandidatesPage } from '@/features/exam-authoring/CandidatesPage'

// SCR-I11 (UC-20), tab "Thí sinh".
export const Route = createFileRoute('/teach/exams/$examId/candidates')({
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
  return <CandidatesPage key={examId} examId={examId} />
}
