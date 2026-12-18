import type { ReactNode } from 'react'
import { Link } from '@tanstack/react-router'
import { ArrowRight, Check } from 'lucide-react'

import { Button } from '@/components/ui/button'
import type { CourseDetail } from '@/features/catalog/api'
import { membership } from '@/features/catalog/course-detail/outline'

/** End of a lesson (Figma 406:23210): what was reached, and the lessons around it. */
export function LessonNav({
  course,
  lessonId,
  completed,
}: {
  course: CourseDetail
  lessonId: string
  completed: boolean
}) {
  const lessons = course.modules.flatMap((module) => module.lessons)
  const index = lessons.findIndex((l) => l.id === lessonId)
  const previous = lessons[index - 1]
  const next = lessons[index + 1]
  const needed = next?.locked ? lessons.find((l) => l.id === next.prerequisiteLessonId) : undefined

  let note: ReactNode = null
  if (needed && needed.id !== lessonId) {
    note = `Bài tiếp theo cần học trước: ${needed.title}`
  } else if (completed) {
    note = (
      <span className="flex items-center gap-2 font-medium text-success">
        <Check aria-hidden className="size-4 shrink-0" />
        {membership(course)?.status === 'COMPLETED'
          ? 'Bạn đã hoàn thành khóa học này'
          : 'Đã hoàn thành bài này'}
      </span>
    )
  } else if (needed) {
    note = {
      SLIDES: 'Xem đến trang cuối để mở bài tiếp theo.',
      VIDEO: 'Xem ít nhất 90% video để mở bài tiếp theo.',
      QUIZ: 'Đạt điểm yêu cầu của quiz để mở bài tiếp theo.',
    }[lessons[index].type as string] ?? 'Đọc hết bài này để mở bài tiếp theo.'
  }

  return (
    <nav aria-label="Chuyển bài" className="flex flex-wrap items-center justify-end gap-2.5">
      <div role="status" className="mr-auto text-sm leading-[21px] text-muted-foreground">
        {note}
      </div>
      {previous && !previous.locked ? (
        <Button asChild variant="outline" size="m" className="bg-surface">
          <Link
            to="/learn/$slug/lessons/$lessonId"
            params={{ slug: course.slug, lessonId: previous.id }}
          >
            Bài trước
          </Link>
        </Button>
      ) : null}
      {!next ? (
        <Button asChild size="m">
          <Link to="/courses/$slug" params={{ slug: course.slug }}>
            Về trang khóa học
          </Link>
        </Button>
      ) : next.locked ? (
        <Button size="m" disabled>
          Bài tiếp theo
          <ArrowRight />
        </Button>
      ) : (
        <Button asChild size="m">
          <Link
            to="/learn/$slug/lessons/$lessonId"
            params={{ slug: course.slug, lessonId: next.id }}
          >
            Bài tiếp theo
            <ArrowRight />
          </Link>
        </Button>
      )}
    </nav>
  )
}
