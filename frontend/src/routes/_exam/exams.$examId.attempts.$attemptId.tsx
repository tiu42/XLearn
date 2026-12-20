import { createFileRoute } from '@tanstack/react-router'

import { examAttemptQuery } from '@/features/exam/api'
import { ExamAttemptPage, type ExamRunnerSearch } from '@/features/exam/ExamRunner'

// SCR-L11 Làm bài thi (UC-11 steps 4–5). ?q= the question shown, from 1.
export const Route = createFileRoute('/_exam/exams/$examId/attempts/$attemptId')({
  validateSearch: (search: Record<string, unknown>): ExamRunnerSearch => {
    const q = Number(search.q)
    return { q: Number.isInteger(q) && q > 0 ? q : undefined }
  },
  loader: ({ context, params }) => {
    void context.queryClient.prefetchQuery(examAttemptQuery(params.attemptId))
  },
  component: AttemptRoute,
})

function AttemptRoute() {
  const { examId, attemptId } = Route.useParams()
  const search = Route.useSearch()
  return <ExamAttemptPage key={attemptId} examId={examId} attemptId={attemptId} search={search} />
}
