import { createFileRoute } from '@tanstack/react-router'

import { examReviewQuery } from '@/features/exam/api'
import { ExamResultPage } from '@/features/exam/ExamResultPage'

// SCR-L12 Kết quả thi (UC-12): one attempt, in the learner layout (the attempt itself runs in
// the bar-less _exam layout).
export const Route = createFileRoute('/_learner/exams/$examId/attempts/$attemptId_/review')({
  loader: ({ context, params }) => {
    void context.queryClient.prefetchQuery(examReviewQuery(params.attemptId))
  },
  component: ExamResultRoute,
})

function ExamResultRoute() {
  const { examId, attemptId } = Route.useParams()
  return <ExamResultPage key={attemptId} examId={examId} attemptId={attemptId} />
}
