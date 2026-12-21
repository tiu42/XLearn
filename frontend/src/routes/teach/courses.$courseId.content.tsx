import { createFileRoute } from '@tanstack/react-router'

import { loadOutline } from '@/features/authoring/outline/api'
import { OutlinePage, OutlineSkeleton } from '@/features/authoring/outline/OutlinePage'

// UC-16: the chapters and lessons of a course.
export const Route = createFileRoute('/teach/courses/$courseId/content')({
  // The other tab stays on screen until this is there; the skeleton shows only after 1 s.
  loader: {
    staleReloadMode: 'blocking',
    handler: ({ context, params }) => loadOutline(context.queryClient, params.courseId),
  },
  preloadStaleTime: 0, // the queries know what is fresh
  pendingComponent: OutlineSkeleton,
  component: OutlineRoute,
})

function OutlineRoute() {
  const { courseId } = Route.useParams()
  return <OutlinePage key={courseId} courseId={courseId} />
}
