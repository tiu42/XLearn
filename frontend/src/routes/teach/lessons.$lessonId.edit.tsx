import { createFileRoute } from '@tanstack/react-router'

import { ContentSkeleton } from '@/features/lesson/LessonStates'
import { loadLessonForm } from '@/features/lesson-editor/api'
import { EditLessonPage } from '@/features/lesson-editor/EditLessonPage'

// UC-16: the settings of a lesson, and its text.
export const Route = createFileRoute('/teach/lessons/$lessonId/edit')({
  // The lesson left stays on screen until this is there; the skeleton shows only after 1 s.
  loader: {
    staleReloadMode: 'blocking',
    handler: ({ context, params }) => loadLessonForm(context.queryClient, params.lessonId),
  },
  preloadStaleTime: 0, // the queries know what is fresh
  pendingComponent: ContentSkeleton,
  component: EditLessonRoute,
})

function EditLessonRoute() {
  const { lessonId } = Route.useParams()
  return <EditLessonPage key={lessonId} lessonId={lessonId} />
}
