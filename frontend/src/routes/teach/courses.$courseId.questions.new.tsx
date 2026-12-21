import { createFileRoute } from '@tanstack/react-router'

import { NewQuestionPage } from '@/features/question-bank/QuestionPage'

// UC-19 step 3.
export const Route = createFileRoute('/teach/courses/$courseId/questions/new')({
  component: NewQuestionRoute,
})

function NewQuestionRoute() {
  const { courseId } = Route.useParams()
  return <NewQuestionPage key={courseId} courseId={courseId} />
}
