import { createFileRoute } from '@tanstack/react-router'

import { ExamQuestionPage } from '@/features/exam-authoring/BankPages'

// A question of the exam's bank.
export const Route = createFileRoute('/teach/exams/$examId/bank/$questionId')({
  component: QuestionRoute,
})

function QuestionRoute() {
  const params = Route.useParams()
  return <ExamQuestionPage key={params.questionId} {...params} />
}
