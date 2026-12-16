import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ChevronDown } from 'lucide-react'

import { formatInstructors } from '@/components/app/course/format'
import { EmptyState } from '@/components/app/EmptyState'
import type { CourseDetail } from '@/features/catalog/api'
import { SlideViewer } from '@/features/slides/SlideViewer'

import { lessonSlidesQuery, type Lesson, type Slide } from './api'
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
          lessonId={lesson.id}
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
  // Kept here: pages without notes must not close them.
  const [notesOpen, setNotesOpen] = useState(false)
  const tracker = useSlideTracker({ userId, lesson, slideCount: slides.length })
  // Reloading may bring a shorter deck than the one the learner was on.
  const slideNo = Math.min(tracker.slideNo, slides.length)
  const notes = slides[slideNo - 1].speakerNotes
  const instructors = formatInstructors(course.instructors.map((i) => i.fullName))

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3">
        <SlideViewer
          slides={slides}
          slideNo={slideNo}
          onSlideChange={tracker.setSlideNo}
          onReload={onReload}
        />
        {notes ? <SpeakerNotes text={notes} open={notesOpen} onToggle={setNotesOpen} /> : null}
      </div>
      <div className="flex flex-col gap-1 wrap-anywhere">
        <h1 className="text-2xl leading-9 font-bold tracking-[-0.48px]">{lesson.title}</h1>
        {instructors ? (
          <p className="text-sm leading-[21px] text-muted-foreground">Giảng viên: {instructors}</p>
        ) : null}
      </div>
      {lesson.body ? (
        <div className="flex max-w-[720px] flex-col gap-4 wrap-anywhere">
          <RichText body={lesson.body} />
        </div>
      ) : null}
      <LessonNav course={course} lessonId={lesson.id} completed={tracker.completed} />
    </div>
  )
}

/** Only when the instructor lets learners read them (Q-59). */
function SpeakerNotes({
  text,
  open,
  onToggle,
}: {
  text: string
  open: boolean
  onToggle: (open: boolean) => void
}) {
  return (
    <details
      open={open}
      onToggle={(event) => onToggle(event.currentTarget.open)}
      className="group/notes rounded-[10px] border bg-panel"
    >
      <summary className="flex min-h-11 cursor-pointer items-center justify-between gap-3 rounded-[10px] px-4 text-sm font-semibold outline-none focus-visible:ring-3 focus-visible:ring-ring/50">
        Ghi chú thuyết minh
        <ChevronDown
          aria-hidden
          className="size-[18px] text-muted-foreground transition-transform group-open/notes:rotate-180"
        />
      </summary>
      <p className="px-4 pb-4 text-[15px] leading-[25px] whitespace-pre-line text-text-secondary">
        {text}
      </p>
    </details>
  )
}
