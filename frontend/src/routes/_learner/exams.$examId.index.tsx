import { createFileRoute } from '@tanstack/react-router'

import { examDetailQuery } from '@/features/exam/api'
import { ExamDetailPage } from '@/features/exam/ExamDetailPage'

// SCR-L20 Chi tiết kỳ thi (UC-10).
export const Route = createFileRoute('/_learner/exams/$examId/')({
  // Starts the request (also on hover) without holding the navigation.
  loader: ({ context, params }) => {
    void context.queryClient.prefetchQuery(examDetailQuery(params.examId))
  },
  component: ExamRoute,
})

function ExamRoute() {
  const { examId } = Route.useParams()
  return <ExamDetailPage key={examId} examId={examId} />
}
