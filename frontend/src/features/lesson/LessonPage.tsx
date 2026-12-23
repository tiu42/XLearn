import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'

import { EmptyState } from '@/components/app/EmptyState'
import { Button } from '@/components/ui/button'
import type { CourseDetail } from '@/features/catalog/api'
import { QuizIntro } from '@/features/quiz/QuizIntro'
import { ApiError, errorMessage } from '@/lib/problem'

import { lessonQuery } from './api'
import { CourseLoader, LessonFrame } from './LessonFrame'
import { LessonNav } from './LessonNav'
import { ContentSkeleton, LoadFailed } from './LessonStates'
import { SlideLesson } from './SlideLesson'
import { TextLesson } from './TextLesson'
import { VideoLesson } from './VideoLesson'

/** Every lesson in its frame (Figma 318:18348); a quiz lesson shows the quiz intro. */
export function LessonPage({
  slug,
  lessonId,
  userId,
}: {
  slug: string
  lessonId: string
  userId: string
}) {
  return (
    <CourseLoader slug={slug}>
      {(course) => (
        <LessonFrame course={course} lessonId={lessonId}>
          <LessonContent key={lessonId} course={course} lessonId={lessonId} userId={userId} />
        </LessonFrame>
      )}
    </CourseLoader>
  )
}

function LessonContent({
  course,
  lessonId,
  userId,
}: {
  course: CourseDetail
  lessonId: string
  userId: string
}) {
  const query = useQuery(lessonQuery(lessonId))
  const lesson = query.data

  if (!lesson) {
    if (!query.isError) return <ContentSkeleton />
    return (
      <LessonError
        course={course}
        lessonId={lessonId}
        error={query.error}
        onRetry={() => void query.refetch()}
      />
    )
  }
  // A lesson of another course does not exist under this course's address.
  if (lesson.courseId !== course.id) return <LessonNotFound slug={course.slug} />
  if (lesson.type === 'SLIDES') {
    return <SlideLesson course={course} lesson={lesson} userId={userId} />
  }
  if (lesson.type === 'VIDEO') {
    return <VideoLesson course={course} lesson={lesson} userId={userId} />
  }
  if (lesson.type === 'QUIZ') return <QuizIntro course={course} lesson={lesson} />
  if (lesson.type === 'TEXT' && lesson.body) {
    return <TextLesson course={course} lesson={lesson} body={lesson.body} userId={userId} />
  }
  return (
    <div className="flex flex-col gap-6">
      <EmptyState
        title="Bài này chưa có nội dung"
        description="Giảng viên chưa xuất bản nội dung. Bạn quay lại sau nhé."
      />
      <LessonNav
        course={course}
        lessonId={lessonId}
        attachments={lesson.attachments}
        completed={lesson.progressStatus === 'COMPLETED'}
      />
    </div>
  )
}

function LessonError({
  course,
  lessonId,
  error,
  onRetry,
}: {
  course: CourseDetail
  lessonId: string
  error: Error
  onRetry: () => void
}) {
  // Any other 4xx (a malformed id) is a lesson that does not exist.
  if (!(error instanceof ApiError) || error.status >= 500 || error.status === 401) {
    return <LoadFailed onRetry={onRetry} />
  }
  if (error.status !== 403) return <LessonNotFound slug={course.slug} />

  const lessons = course.modules.flatMap((m) => m.lessons)
  const neededId = lessons.find((l) => l.id === lessonId)?.prerequisiteLessonId
  const needed =
    error.code === 'PREREQUISITE_REQUIRED' ? lessons.find((l) => l.id === neededId) : undefined
  if (needed) {
    return (
      <EmptyState
        title="Bài này chưa mở"
        description={`Bạn cần học xong “${needed.title}” trước.`}
        action={
          <Button asChild size="m">
            <Link
              to="/learn/$slug/lessons/$lessonId"
              params={{ slug: course.slug, lessonId: needed.id }}
            >
              Học bài đó
            </Link>
          </Button>
        }
      />
    )
  }
  return (
    <EmptyState
      title="Bạn chưa mở được bài này"
      description={errorMessage(error)}
      action={<CourseLink slug={course.slug} />}
    />
  )
}

function LessonNotFound({ slug }: { slug: string }) {
  return (
    <EmptyState
      title="Không tìm thấy bài học"
      description="Bài học không tồn tại hoặc đã được gỡ khỏi khóa."
      action={<CourseLink slug={slug} />}
    />
  )
}

function CourseLink({ slug }: { slug: string }) {
  return (
    <Button asChild size="m">
      <Link to="/courses/$slug" params={{ slug }}>
        Về trang khóa học
      </Link>
    </Button>
  )
}
