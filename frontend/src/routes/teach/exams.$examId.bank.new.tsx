import { createFileRoute } from '@tanstack/react-router'

import { ExamNewQuestionPage } from '@/features/exam-authoring/BankPages'

// A new question in the exam's bank.
export const Route = createFileRoute('/teach/exams/$examId/bank/new')({
  component: NewQuestionRoute,
})

function NewQuestionRoute() {
  const { examId } = Route.useParams()
  return <ExamNewQuestionPage key={examId} examId={examId} />
}
