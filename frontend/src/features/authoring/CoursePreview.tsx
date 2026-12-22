import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { Eye } from 'lucide-react'
import { Dialog } from 'radix-ui'

import { EmptyState } from '@/components/app/EmptyState'
import { Button } from '@/components/ui/button'
import type { CourseDetail } from '@/features/catalog/api'
import {
  CourseDetailSkeleton,
  CourseDetailView,
} from '@/features/catalog/course-detail/CourseDetailPage'

import { coursePreviewQuery, type CourseStatus } from './api'
import { toPreview, type CourseValues } from './form'
import { PREVIEW_NOTICE } from './format'
import { LessonPreview } from './LessonPreview'

type OverlayProps = {
  /** e.g. "Có thay đổi chưa lưu." */
  notice: string
  backLabel?: string
  onBack: () => void
  /** The page's own save button, say. */
  action: ReactNode
}

type PreviewProps = Omit<OverlayProps, 'action'> & {
  values: CourseValues
  coverUrl: string | null
  /** The page's own save button. */
  saveButton: ReactNode
}

/**
 * UC-15 step 5: the learner's course page, before joining, with what the form holds now, saved
 * or not. Over the form rather than in another tab, which could not see unsaved changes
 * (21/12/2026). Its lessons open here too, as last saved. Mounted only while open.
 */
export function CoursePreview({
  courseId,
  values,
  coverUrl,
  saveButton,
  ...overlay
}: PreviewProps & { courseId: string }) {
  return (
    <PreviewOverlay {...overlay} action={saveButton}>
      <Loaded courseId={courseId} change={(course) => toPreview(values, course, coverUrl)} />
    </PreviewOverlay>
  )
}

/** From the course list: the course as saved. */
export function SavedCoursePreview({
  course,
  notice = PREVIEW_NOTICE[course.status],
  editable = true,
  onBack,
}: {
  course: { id: string; status: CourseStatus }
  notice?: string
  /** False for a course the user does not teach: it can only be looked at. */
  editable?: boolean
  onBack: () => void
}) {
  return (
    <PreviewOverlay
      notice={notice}
      backLabel="Đóng"
      onBack={onBack}
      action={
        editable ? (
          <Button asChild size="s">
            <Link to="/teach/courses/$courseId/edit" params={{ courseId: course.id }}>
              Chỉnh sửa
            </Link>
          </Button>
        ) : undefined
      }
    >
      <Loaded courseId={course.id} />
    </PreviewOverlay>
  )
}

function Loaded({
  courseId,
  change = (course) => course,
}: {
  courseId: string
  /** Puts the form's values over the saved ones. */
  change?: (course: CourseDetail) => CourseDetail
}) {
  const query = useQuery(coursePreviewQuery(courseId))
  return (
    <>
      {query.data ? (
        <Pages course={change(query.data)} />
      ) : query.isError ? (
        <EmptyState
          title="Không tải được bản xem trước"
          description="Kiểm tra kết nối mạng rồi thử lại."
          action={
            <Button size="m" onClick={() => void query.refetch()}>
              Thử lại
            </Button>
          }
        />
      ) : (
        <CourseDetailSkeleton />
      )}
    </>
  )
}

/** The course page, or one of its lessons. */
function Pages({ course }: { course: CourseDetail }) {
  const [lessonId, setLessonId] = useState<string | null>(null)
  const top = useRef<HTMLDivElement>(null)
  const moved = useRef(false)
  useEffect(() => {
    if (!moved.current) return
    top.current?.scrollIntoView()
    top.current?.focus({ preventScroll: true })
  }, [lessonId])

  function open(id: string | null) {
    moved.current = true
    setLessonId(id)
  }

  return (
    <div ref={top} tabIndex={-1} className="scroll-mt-6 outline-none">
      {lessonId ? (
        <LessonPreview
          course={course}
          lessonId={lessonId}
          onOpen={open}
          onBack={() => open(null)}
        />
      ) : (
        <CourseDetailView course={course} preview onOpenLesson={open} />
      )}
    </div>
  )
}

/** A course being created has no lessons yet: nothing to fetch. */
export function NewCoursePreview({
  instructor,
  values,
  coverUrl,
  saveButton,
  ...overlay
}: PreviewProps & { instructor: CourseDetail['instructors'][number] }) {
  const empty = {
    id: '',
    slug: '',
    publishedAt: null,
    lessonCount: 0,
    quizCount: 0,
    modules: [],
    enrollment: null,
    instructors: [instructor],
    attachments: [],
  }
  return (
    <PreviewOverlay {...overlay} action={saveButton}>
      <CourseDetailView course={toPreview(values, empty, coverUrl)} preview />
    </PreviewOverlay>
  )
}

/** Over the whole page, with the yellow bar on top. */
export function PreviewOverlay({
  notice,
  backLabel = 'Quay lại chỉnh sửa',
  onBack,
  action,
  children,
}: OverlayProps & { children: ReactNode }) {
  return (
    <Dialog.Root open onOpenChange={(open) => !open && onBack()}>
      <Dialog.Portal>
        <Dialog.Content
          aria-describedby={undefined}
          // The page decides: the preview button, or the first wrong field after a save.
          onCloseAutoFocus={(e) => e.preventDefault()}
          onEscapeKeyDown={(e) => {
            // Esc in a question over the video is for that question.
            const dialog = e.target instanceof Element ? e.target.closest('[role="dialog"]') : null
            if (dialog?.parentElement?.closest('[role="dialog"]')) e.preventDefault()
          }}
          className="fixed inset-0 z-50 flex animate-in flex-col bg-background outline-none fade-in-0 motion-reduce:animate-none"
        >
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-warning/30 bg-warning-subtle px-4 py-3 sm:px-6">
            <Eye aria-hidden className="size-[18px] shrink-0 text-warning" />
            <p className="min-w-0 flex-1 basis-60 text-sm leading-[21px]">
              <Dialog.Title asChild>
                <span className="font-semibold">Bạn đang xem trước.</span>
              </Dialog.Title>{' '}
              <span aria-live="polite">{notice}</span>
            </p>
            <div className="flex flex-wrap gap-3">
              <Dialog.Close asChild>
                <Button variant="outline" size="s" className="border-input bg-surface">
                  {backLabel}
                </Button>
              </Dialog.Close>
              {action}
            </div>
          </div>
          <div className="flex-1 overflow-y-auto">
            <div className="mx-auto max-w-[1192px] px-4 py-6 sm:px-10">{children}</div>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
