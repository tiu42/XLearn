import { useQuery } from '@tanstack/react-query'

import { EmptyState } from '@/components/app/EmptyState'
import type { CourseDetail } from '@/features/catalog/api'
import { SlideViewer } from '@/features/slides/SlideViewer'

import { lessonSlidesQuery, type Lesson, type Slide } from './api'
import { LessonHeading } from './LessonHeading'
import { LessonNav } from './LessonNav'
import { ContentSkeleton, LoadFailed } from './LessonStates'
import { RichText } from './RichText'
import { useSlideTracker } from './use-slide-tracker'

type Props = { course: CourseDetail; lesson: Lesson; userId: string }

/** SCR-L18 Bài học slide (UC-06). Figma 330:14639. */
export function SlideLesson({ course, lesson, userId }: Props) {
  const query = useQuery(lessonSlidesQuery(lesson.id))
  const slides = query.data

  if (!slides) {
    if (!query.isError) return <ContentSkeleton />
    return <LoadFailed onRetry={() => void query.refetch()} />
  }
  if (slides.length === 0) {
    return (
      <div className="flex flex-col gap-6">
        <EmptyState
          title="Bài này chưa có nội dung"
          description="Giảng viên chưa xuất bản bộ slide. Bạn quay lại sau nhé."
        />
        <LessonNav
          course={course}
          lessonId={lesson.id} attachments={lesson.attachments}
          completed={lesson.progressStatus === 'COMPLETED'}
        />
      </div>
    )
  }
  return (
    <Slides
      course={course}
      lesson={lesson}
      userId={userId}
      slides={slides}
      onReload={() => query.refetch()}
    />
  )
}

function Slides({
  course,
  lesson,
  userId,
  slides,
  onReload,
}: Props & { slides: Slide[]; onReload: () => Promise<unknown> }) {
  const tracker = useSlideTracker({ userId, lesson, slideCount: slides.length })
  // Reloading may bring a shorter deck than the one the learner was on.
  const slideNo = Math.min(tracker.slideNo, slides.length)

  return (
    <div className="flex flex-col gap-6">
      <SlideViewer
        slides={slides}
        slideNo={slideNo}
        onSlideChange={tracker.setSlideNo}
        onReload={onReload}
      />
      <LessonHeading course={course} title={lesson.title} />
      {lesson.body ? (
        <div className="flex max-w-[720px] flex-col gap-4 wrap-anywhere">
          <RichText body={lesson.body} />
        </div>
      ) : null}
      <LessonNav course={course} lessonId={lesson.id} attachments={lesson.attachments} completed={tracker.completed} />
    </div>
  )
}
