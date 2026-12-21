import type { ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Eye } from 'lucide-react'
import { Dialog } from 'radix-ui'

import { EmptyState } from '@/components/app/EmptyState'
import { Button } from '@/components/ui/button'
import type { CourseDetail } from '@/features/catalog/api'
import {
  CourseDetailSkeleton,
  CourseDetailView,
} from '@/features/catalog/course-detail/CourseDetailPage'

import { coursePreviewQuery } from './api'
import { toPreview, type CourseValues } from './form'

type PreviewProps = {
  values: CourseValues
  coverUrl: string | null
  /** e.g. "Có thay đổi chưa lưu." */
  notice: string
  onBack: () => void
  /** The page's own save button. */
  saveButton: ReactNode
}

/**
 * UC-15 step 5: the learner's course page, before joining, with what the form holds now, saved
 * or not. Over the form rather than in another tab, which could not see unsaved changes
 * (21/12/2026). Lessons do not open yet (UC-16). Mounted only while open.
 */
export function CoursePreview({
  courseId,
  ...props
}: PreviewProps & { courseId: string }) {
  const query = useQuery(coursePreviewQuery(courseId))
  return (
    <Overlay {...props}>
      {query.data ? (
        <CourseDetailView course={toPreview(props.values, query.data, props.coverUrl)} preview />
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
    </Overlay>
  )
}

/** A course being created has no lessons yet: nothing to fetch. */
export function NewCoursePreview({
  instructor,
  ...props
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
  }
  return (
    <Overlay {...props}>
      <CourseDetailView course={toPreview(props.values, empty, props.coverUrl)} preview />
    </Overlay>
  )
}

function Overlay({
  notice,
  onBack,
  saveButton,
  children,
}: PreviewProps & { children: ReactNode }) {
  return (
    <Dialog.Root open onOpenChange={(open) => !open && onBack()}>
      <Dialog.Portal>
        <Dialog.Content
          aria-describedby={undefined}
          // The page decides: the preview button, or the first wrong field after a save.
          onCloseAutoFocus={(e) => e.preventDefault()}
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
                  Quay lại chỉnh sửa
                </Button>
              </Dialog.Close>
              {saveButton}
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
