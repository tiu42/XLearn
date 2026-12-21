import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { ArchiveRestore, Eye } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { Button } from '@/components/ui/button'
import { courseSummaryQuery } from '@/features/learners/api'
import { ApiError } from '@/lib/problem'

import type { AuthoringCourse } from '../api'
import { CourseHeader } from '../CourseHeader'
import { SavedCoursePreview } from '../CoursePreview'
import { CourseTabs } from '../CourseTabs'
import { SaveFailedToast } from '../SaveFailedToast'
import { usePreview } from '../use-preview'
import { useSaveFailure } from '../use-save-failure'
import {
  outlineQuery,
  useChangeOutline,
  useReorder,
  type ArchivedLesson,
  type LessonType,
  type Outline,
  type OutlineModule,
} from './api'
import { LESSON_TYPES } from './format'
import { DeleteDialog, NameDialog, type DeleteTarget } from './OutlineDialogs'
import { OutlineTree } from './OutlineTree'

/** Nội dung of a course (UC-16 steps 1, 2, 5 and 6a). Figma 335:14410. */
export function OutlinePage({ courseId }: { courseId: string }) {
  const course = useQuery(courseSummaryQuery(courseId))
  const outline = useQuery(outlineQuery(courseId))
  if (course.data && outline.data) {
    return <Content course={course.data} outline={outline.data} />
  }
  const error = course.error ?? outline.error
  if (!error) return <OutlineSkeleton />
  return error instanceof ApiError && [400, 404].includes(error.status) ? (
    <EmptyState
      title="Không tìm thấy khóa học"
      description="Khóa học không tồn tại, đã bị xóa hoặc bạn không phụ trách khóa này."
      action={
        <Button asChild size="m">
          <Link to="/teach/courses">Khóa học của tôi</Link>
        </Button>
      }
    />
  ) : (
    <EmptyState
      title="Không tải được nội dung khóa học"
      description="Kiểm tra kết nối mạng rồi thử lại."
      action={
        <Button
          size="m"
          onClick={() => {
            void course.refetch()
            void outline.refetch()
          }}
        >
          Thử lại
        </Button>
      }
    />
  )
}

type Open =
  | { kind: 'addModule' }
  | { kind: 'rename'; module: OutlineModule }
  | { kind: 'addLesson'; module: OutlineModule; type: LessonType }
  | { kind: 'delete'; target: DeleteTarget }

function Content({ course, outline }: { course: AuthoringCourse; outline: Outline }) {
  const [open, setOpen] = useState<Open | null>(null)
  const reorder = useReorder(course.id)
  const { failure, clear, showError } = useSaveFailure()
  const preview = usePreview()
  const lessons = outline.modules.flatMap((m) => m.lessons)
  const close = () => setOpen(null)
  const addModule = (
    <Button size="s" onClick={() => setOpen({ kind: 'addModule' })}>
      Thêm chương
    </Button>
  )

  return (
    <>
      <SaveFailedToast failure={failure} title="Chưa lưu được thay đổi" onClose={clear} />
      <CourseHeader course={course}>
        <Button
          id={preview.buttonId}
          variant="outline"
          size="m"
          className="border-input bg-surface"
          onClick={preview.open}
        >
          <Eye aria-hidden />
          Xem trước
        </Button>
      </CourseHeader>
      <CourseTabs courseId={course.id} learnerCount={course.learnerCount} />

      <section aria-label="Chương và bài học" className="rounded-2xl border bg-card p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-sm leading-[21px] font-semibold">
            {outline.modules.length} chương · {lessons.length} bài
          </h2>
          {outline.modules.length ? addModule : null}
        </div>
        {outline.modules.length ? (
          <OutlineTree
            outline={outline}
            actions={{
              onReorder: (order) => reorder.mutate(order, { onError: (error) => showError(error) }),
              onAddLesson: (module, type) => setOpen({ kind: 'addLesson', module, type }),
              onRename: (module) => setOpen({ kind: 'rename', module }),
              onDeleteModule: (module) => setOpen({ kind: 'delete', target: { module } }),
              onDeleteLesson: (lesson) => setOpen({ kind: 'delete', target: { lesson } }),
            }}
          />
        ) : (
          <EmptyState
            title="Khóa chưa có chương nào"
            description="Thêm chương đầu tiên, rồi thêm các bài học vào chương."
            action={addModule}
          />
        )}
        {course.status === 'PUBLISHED' ? (
          <p className="mt-4 text-[13px] leading-5 text-muted-foreground">
            Khóa đã xuất bản: tên, thứ tự và việc xóa có hiệu lực với người học ngay. Bài mới và nội
            dung vừa sửa chỉ đến người học ở lần xuất bản tới.
          </p>
        ) : null}
      </section>

      <Archived courseId={course.id} lessons={outline.archivedLessons} onError={(error) => showError(error)} />

      {preview.isOpen ? <SavedCoursePreview course={course} onBack={preview.back} /> : null}
      {open?.kind === 'addModule' ? (
        <NameDialog
          courseId={course.id}
          heading="Thêm chương"
          label="Tên chương"
          confirm="Thêm chương"
          toChange={(title) => ({ kind: 'addModule', title })}
          onClose={close}
        />
      ) : null}
      {open?.kind === 'rename' ? (
        <NameDialog
          courseId={course.id}
          heading="Đổi tên chương"
          label="Tên chương"
          initial={open.module.title}
          confirm="Lưu"
          toChange={(title) => ({ kind: 'renameModule', moduleId: open.module.id, title })}
          onClose={close}
        />
      ) : null}
      {open?.kind === 'addLesson' ? (
        <NameDialog
          courseId={course.id}
          heading={`Thêm bài học: ${LESSON_TYPES[open.type].label}`}
          label="Tên bài học"
          confirm="Thêm bài học"
          toChange={(title) => ({
            kind: 'addLesson',
            moduleId: open.module.id,
            type: open.type,
            title,
          })}
          onClose={close}
        />
      ) : null}
      {open?.kind === 'delete' ? (
        <DeleteDialog courseId={course.id} target={open.target} all={lessons} onClose={close} />
      ) : null}
    </>
  )
}

function Archived({
  courseId,
  lessons,
  onError,
}: {
  courseId: string
  lessons: ArchivedLesson[]
  onError: (error: Error) => void
}) {
  const change = useChangeOutline(courseId)
  if (lessons.length === 0) return null
  return (
    <section aria-labelledby="archived-lessons" className="mt-5 rounded-2xl border bg-card p-5">
      <h2 id="archived-lessons" className="text-base leading-6 font-semibold">
        Bài đã lưu trữ
      </h2>
      <p className="mb-3 text-[13px] leading-5 text-muted-foreground">
        Người học không thấy các bài này; lịch sử học được giữ nguyên.
      </p>
      <ul className="overflow-hidden rounded-xl border">
        {lessons.map((lesson) => {
          const { Icon, label } = LESSON_TYPES[lesson.type]
          return (
            <li key={lesson.id} className="flex items-center gap-3 px-4 py-2.5 not-first:border-t">
              <Icon aria-hidden className="size-[18px] shrink-0 text-muted-foreground" />
              <div className="min-w-0 flex-1">
                <p className="text-sm leading-[21px] font-semibold break-words">{lesson.title}</p>
                <p className="text-[13px] leading-5 text-muted-foreground">
                  {label} · {lesson.moduleTitle}
                </p>
              </div>
              <Button
                variant="outline"
                size="lg"
                className="border-input bg-surface"
                aria-label={`Khôi phục bài ${lesson.title}`}
                disabled={change.isPending}
                onClick={() =>
                  change.mutate({ kind: 'restoreLesson', lessonId: lesson.id }, { onError })
                }
              >
                <ArchiveRestore aria-hidden />
                Khôi phục
              </Button>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

/** 5.10: nothing at all during the first 300 ms. */
export function OutlineSkeleton() {
  return (
    <div
      role="status"
      aria-label="Đang tải nội dung khóa học"
      className="h-[560px] animate-in rounded-2xl border bg-subtle delay-300 fill-mode-both fade-in-0"
    />
  )
}
