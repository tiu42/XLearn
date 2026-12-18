import { createFileRoute } from '@tanstack/react-router'

import { courseDetailQuery } from '@/features/catalog/api'
import { QuizAttemptPage, type RunnerSearch } from '@/features/quiz/QuizRunner'

// SCR-L08 Làm quiz (UC-08 steps 3–4). Not nested in the lesson route; no AI panel (exams and
// quizzes are kept away from AI). ?q= question shown, ?summary=1 the summary before submitting.
export const Route = createFileRoute('/_study/learn/$slug/lessons/$lessonId_/attempts/$attemptId')({
  validateSearch: (search: Record<string, unknown>): RunnerSearch => {
    const q = Number(search.q)
    return {
      q: Number.isInteger(q) && q > 0 ? q : undefined,
      summary: search.summary === true || search.summary === 1 || search.summary === '1' ? true : undefined,
    }
  },
  loader: ({ context, params }) => {
    void context.queryClient.prefetchQuery(courseDetailQuery(params.slug))
  },
  component: AttemptRoute,
})

function AttemptRoute() {
  const { slug, lessonId, attemptId } = Route.useParams()
  const search = Route.useSearch()
  return (
    <QuizAttemptPage
      key={attemptId}
      slug={slug}
      lessonId={lessonId}
      attemptId={attemptId}
      search={search}
    />
  )
}
