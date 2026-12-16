import { createFileRoute, Link } from '@tanstack/react-router'

import { EmptyState } from '@/components/app/EmptyState'
import { Button } from '@/components/ui/button'

// SCR-L06/L07/L18/L08 Bài học (UC-05, UC-06, UC-08) — placeholder.
export const Route = createFileRoute('/_learner/learn/$slug/lessons/$lessonId')({
  component: LessonRoute,
})

function LessonRoute() {
  const { slug } = Route.useParams()
  return (
    <EmptyState
      title="Trang bài học đang được xây dựng"
      description="Bạn sẽ học video, bài đọc, slide và làm quiz tại đây."
      action={
        <Button asChild size="m">
          <Link to="/courses/$slug" params={{ slug }}>
            Về trang khóa học
          </Link>
        </Button>
      }
    />
  )
}
