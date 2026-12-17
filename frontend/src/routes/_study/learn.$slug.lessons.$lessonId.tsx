import { createFileRoute } from '@tanstack/react-router'

import { courseDetailQuery } from '@/features/catalog/api'
import { LessonPage } from '@/features/lesson/LessonPage'

// SCR-L06/L07/L18/L08 Bài học (UC-05, UC-06, UC-08). Text and slide lessons have content so far.
export const Route = createFileRoute('/_study/learn/$slug/lessons/$lessonId')({
  loader: ({ context, params }) => {
    void context.queryClient.prefetchQuery(courseDetailQuery(params.slug))
  },
  component: LessonRoute,
})

function LessonRoute() {
  const { slug, lessonId } = Route.useParams()
  const { me } = Route.useRouteContext()
  return <LessonPage key={slug} slug={slug} lessonId={lessonId} userId={me.id} />
}
