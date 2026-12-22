import { createFileRoute } from '@tanstack/react-router'

import { QuestionPage } from '@/features/question-bank/QuestionPage'

// UC-19 steps 3–5.
export const Route = createFileRoute('/teach/courses/$courseId/questions/$questionId')({
  component: QuestionRoute,
})

function QuestionRoute() {
  const params = Route.useParams()
  return <QuestionPage key={params.questionId} {...params} />
}
