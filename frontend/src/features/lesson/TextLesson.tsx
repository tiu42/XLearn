import { useRef } from 'react'

import { formatInstructors, vnDay } from '@/components/app/course/format'
import type { CourseDetail } from '@/features/catalog/api'

import type { Lesson } from './api'
import { LessonNav } from './LessonNav'
import { RichText } from './RichText'
import { useReadingTracker } from './use-reading-tracker'

/** SCR-L07 Bài học văn bản (UC-06). Figma 318:18368. */
export function TextLesson({
  course,
  lesson,
  body,
  userId,
}: {
  course: CourseDetail
  lesson: Lesson
  body: Record<string, unknown>
  userId: string
}) {
  const articleRef = useRef<HTMLElement>(null)
  const endRef = useRef<HTMLDivElement>(null)
  const completed = useReadingTracker({ userId, lesson, articleRef, endRef })

  const byline = [
    formatInstructors(course.instructors.map((i) => i.fullName)),
    lesson.updatedAt ? `Cập nhật ${formatMonth(lesson.updatedAt)}` : null,
  ].filter(Boolean)

  return (
    <div className="flex flex-col gap-6">
      <article ref={articleRef} className="flex flex-col gap-3.5 wrap-anywhere">
        <h1 className="text-[30px] leading-[38px] font-bold">{lesson.title}</h1>
        {byline.length ? (
          <p className="text-[13px] leading-5 text-muted-foreground">{byline.join(' · ')}</p>
        ) : null}
        <RichText body={body} images={lesson.imageUrls} />
        <div ref={endRef} aria-hidden className="h-px" />
      </article>
      <LessonNav course={course} lessonId={lesson.id} attachments={lesson.attachments} completed={completed} />
    </div>
  )
}

/** "10/2026", in Vietnam. */
function formatMonth(timestamp: string): string {
  const [year, month] = vnDay(timestamp).split('-')
  return `${month}/${year}`
}
