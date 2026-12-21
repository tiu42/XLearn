import { createFileRoute } from '@tanstack/react-router'

import { GradingPage } from '@/features/exam-authoring/GradingPage'

// SCR-I12 (UC-20 step 5): one attempt, to read and to grade.
export const Route = createFileRoute('/teach/exams/$examId/attempts/$attemptId')({
  component: GradingRoute,
})

function GradingRoute() {
  const { examId, attemptId } = Route.useParams()
  return <GradingPage key={attemptId} examId={examId} attemptId={attemptId} />
}
