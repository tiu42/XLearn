import { createFileRoute } from '@tanstack/react-router'

import { courseDetailQuery } from '@/features/catalog/api'
import { QuizReviewPage } from '@/features/quiz/QuizReview'

// SCR-L08 Kết quả và xem lại lượt làm (UC-08 steps 5–6). No AI panel.
export const Route = createFileRoute(
  '/_study/learn/$slug/lessons/$lessonId_/attempts/$attemptId_/review',
)({
  loader: ({ context, params }) => {
    void context.queryClient.prefetchQuery(courseDetailQuery(params.slug))
  },
  component: ReviewRoute,
})

function ReviewRoute() {
  const { slug, lessonId, attemptId } = Route.useParams()
  return <QuizReviewPage key={attemptId} slug={slug} lessonId={lessonId} attemptId={attemptId} />
}
