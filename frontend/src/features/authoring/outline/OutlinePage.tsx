import { useEffect, useId, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import { ArchiveRestore, CircleAlert, Eye } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { courseSummaryQuery } from '@/features/learners/api'
import { ApiError, errorMessage } from '@/lib/problem'

import type { AuthoringCourse } from '../api'
import { CourseHeader } from '../CourseHeader'
import { SavedCoursePreview } from '../CoursePreview'
import { PREVIEW_NOTICE } from '../format'
import { LeaveGuard } from '../LeaveGuard'
import { PublishButton } from '../publishing/PublishButton'
import { SaveFailedToast } from '../SaveFailedToast'
import { usePreview } from '../use-preview'
import { useSaveFailure } from '../use-save-failure'
import {
  outlineQuery,
  useSaveOutline,
  type ArchivedLesson,
  type LessonType,
  type Outline,
  type OutlineLesson,
  type OutlineModule,
} from './api'
import * as draft from './draft'
import { LESSON_TYPES } from './format'
import { NameDialog, SaveDialog } from './OutlineDialogs'
import { arrange } from './order'
import { OutlineTree } from './OutlineTree'

/** Nội dung of a course (UC-16 steps 1, 2, 5, 6a): changed, then saved in one go. Figma 335:14410. */
export function OutlinePage({ courseId }: { courseId: string }) {
  const course = useQuery(courseSummaryQuery(courseId))
  const outline = useQuery(outlineQuery(courseId))
  if (course.data && outline.data) {
    return (
      <Content
        course={course.data}
        saved={outline.data}
        reload={async () => !(await outline.refetch()).isError}
        reloading={outline.isFetching}
      />
    )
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
  | { kind: 'save' }
  | { kind: 'openLesson'; lesson: OutlineLesson }
  | { kind: 'discard' }

function Content({
  course,
  saved,
  reload,
  reloading,
}: {
  course: AuthoringCourse
  saved: Outline
  /** False when it did not come through. */
  reload: () => Promise<boolean>
  reloading: boolean
}) {
  const navigate = useNavigate()
  /** The changes, on top of the outline they were made from; null when there are none. */
  const [changes, setChanges] = useState<{ base: Outline; outline: Outline } | null>(null)
  const base = changes?.base ?? saved
  const outline = changes?.outline ?? saved
  const isDirty = changes !== null
  const [open, setOpen] = useState<Open | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [failedAt, setFailedAt] = useState('')
  /** On the way to a lesson, just after saving. */
  const leaving = useRef(false)
  const save = useSaveOutline(course.id)
  const { failure, clear, showError } = useSaveFailure()
  const preview = usePreview()
  const lessonCount = outline.modules.reduce((n, m) => n + m.lessons.length, 0)
  const effects = draft.removalEffects(base, outline)
  const conflict =
    isDirty && save.error instanceof ApiError && save.error.code === 'PRECONDITION_FAILED'
  /** Waiting for the owner to publish it: nothing changes meanwhile (22/12/2026). */
  const locked = course.publishRequest?.status === 'PENDING'
  const close = () => setOpen(null)

  function change(next: Outline) {
    setNotice(null)
    clear()
    setChanges(draft.isChanged(base, next) ? { base, outline: next } : null)
  }

  function move(next: Outline) {
    const broken = draft.brokenPrerequisite(outline, next)
    if (!broken) return change(next)
    setFailedAt('Không chuyển được')
    const { lesson, needed } = broken
    const message = `“${lesson.title}” phải đứng sau bài điều kiện của nó là “${needed.title}”.`
    showError(new Error(message), message)
  }

  async function saveNow(): Promise<boolean> {
    if (save.isPending) return false
    close()
    clear()
    try {
      await save.mutateAsync({ input: draft.toInput(base, outline), etag: base.etag })
    } catch (error) {
      // A conflict has its own notice, at the top, with the way out of it.
      if (error instanceof ApiError && error.code === 'PRECONDITION_FAILED') {
        window.scrollTo({ top: 0 })
      } else {
        setFailedAt('Chưa lưu được thay đổi')
        showError(error as Error)
      }
      return false
    }
    setChanges(null)
    setNotice('Đã lưu thay đổi.')
    return true
  }

  async function saveAndOpen(lessonId: string) {
    if (!(await saveNow())) return
    leaving.current = true
    await navigate({ to: '/teach/lessons/$lessonId/edit', params: { lessonId } })
    leaving.current = false
  }

  /** Back to what is saved, read again when that has moved on. */
  async function discard() {
    close()
    if (conflict && !(await reload())) {
      setFailedAt('Chưa tải được bản mới nhất')
      return showError(new Error(), 'Kiểm tra kết nối mạng rồi thử lại.')
    }
    save.reset()
    clear()
    setChanges(null)
  }

  /** Asks first when something goes away. */
  const requestSave = () => (effects.length ? setOpen({ kind: 'save' }) : void saveNow())

  const latest = useRef(requestSave)
  const canSave = isDirty && !save.isPending && !conflict && !locked
  const canSaveByKey = canSave && open === null && !preview.isOpen
  useEffect(() => {
    latest.current = canSaveByKey ? requestSave : () => undefined
  })
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (!(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== 's') return
      event.preventDefault()
      latest.current()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])

  const addModule = (
    <Button size="s" variant="outline" onClick={() => setOpen({ kind: 'addModule' })}>
      Thêm chương
    </Button>
  )

  return (
    <>
      <SaveFailedToast failure={failure} title={failedAt} onClose={clear} />
      <LeaveGuard isDirty={() => isDirty && !leaving.current} of="nội dung khóa học" />
      <CourseHeader course={course} notice={isDirty ? null : notice}>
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
        {isDirty ? (
          <Button
            variant="outline"
            size="m"
            className="border-input bg-surface"
            disabled={save.isPending}
            onClick={() => setOpen({ kind: 'discard' })}
          >
            Bỏ thay đổi
          </Button>
        ) : null}
        {locked ? null : (
          <Button
            size="m"
            variant="outline"
            className="border-input bg-surface"
            disabled={!canSave}
            onClick={requestSave}
          >
            {save.isPending ? 'Đang lưu…' : 'Lưu thay đổi'}
          </Button>
        )}
        <PublishButton
          course={course}
          hasUnsavedChanges={isDirty}
          onDone={(message) => {
            clear()
            setNotice(message)
          }}
          onError={(error) => {
            setFailedAt('Chưa xuất bản được')
            showError(error)
          }}
        />
      </CourseHeader>

      {conflict ? (
        <Alert variant="warning" className="mb-5" dismissible>
          <CircleAlert />
          <AlertDescription className="flex flex-wrap items-center gap-x-4 gap-y-2 text-[13px] leading-5">
            {errorMessage(save.error)}
            <Button
              variant="outline"
              size="s"
              className="bg-surface"
              disabled={reloading}
              onClick={() => void discard()}
            >
              Tải bản mới nhất
            </Button>
          </AlertDescription>
        </Alert>
      ) : null}

      {/* What is typed while it is being saved would be lost. */}
      <div inert={save.isPending || locked}>
        <section aria-label="Chương và bài học" className="rounded-2xl border bg-card p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-sm leading-[21px] font-semibold">
              {outline.modules.length} chương · {lessonCount} bài
            </h2>
            {outline.modules.length ? addModule : null}
          </div>
          {outline.modules.length ? (
            <OutlineTree
              outline={outline}
              isDirty={isDirty}
              unsaved={draft.unsavedIds(base, outline)}
              actions={{
                onReorder: (order) => move(arrange(outline, order)),
                onAddLesson: (module, type) => setOpen({ kind: 'addLesson', module, type }),
                onRename: (module) => setOpen({ kind: 'rename', module }),
                onDeleteModule: (module) => change(draft.removeModule(base, outline, module.id)),
                onDeleteLesson: (lesson) => change(draft.removeLesson(base, outline, lesson.id)),
                onOpenLesson: (lesson) => setOpen({ kind: 'openLesson', lesson }),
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
              Khóa đã xuất bản: mọi thay đổi, kể cả tên, thứ tự và việc xóa bài, chỉ đến người học
              khi khóa được xuất bản lại.
            </p>
          ) : null}
        </section>

        <LeftOut
          title="Bài sẽ bỏ khi xuất bản lại"
          hint="Người học vẫn thấy các bài này đến khi khóa được xuất bản lại."
          lessons={outline.archivedLessons.filter((l) => l.status === 'PUBLISHED')}
          onRestore={(id) => change(draft.restoreLesson(outline, id))}
        />
        <LeftOut
          title="Bài đã lưu trữ"
          hint="Người học không thấy các bài này; lịch sử học được giữ nguyên."
          lessons={outline.archivedLessons.filter((l) => l.status !== 'PUBLISHED')}
          onRestore={(id) => change(draft.restoreLesson(outline, id))}
        />
      </div>

      {preview.isOpen ? (
        <SavedCoursePreview
          course={course}
          notice={
            isDirty
              ? 'Đây là bản đã lưu: các thay đổi chưa lưu không có ở đây.'
              : PREVIEW_NOTICE[course.status]
          }
          onBack={preview.back}
        />
      ) : null}
      {open?.kind === 'addModule' ? (
        <NameDialog
          heading="Thêm chương"
          label="Tên chương"
          confirm="Thêm chương"
          onSubmit={(title) => change(draft.addModule(outline, title))}
          onClose={close}
        />
      ) : null}
      {open?.kind === 'rename' ? (
        <NameDialog
          heading="Đổi tên chương"
          label="Tên chương"
          initial={open.module.title}
          confirm="Đổi tên"
          onSubmit={(title) => change(draft.renameModule(outline, open.module.id, title))}
          onClose={close}
        />
      ) : null}
      {open?.kind === 'addLesson' ? (
        <NameDialog
          heading={`Thêm bài học: ${LESSON_TYPES[open.type].label}`}
          label="Tên bài học"
          confirm="Thêm bài học"
          onSubmit={(title) => change(draft.addLesson(outline, open.module.id, open.type, title))}
          onClose={close}
        />
      ) : null}
      {open?.kind === 'save' ? (
        <SaveDialog
          heading="Lưu thay đổi?"
          effects={effects}
          confirm="Lưu thay đổi"
          cancel="Hủy"
          onConfirm={() => void saveNow()}
          onClose={close}
        />
      ) : null}
      {open?.kind === 'openLesson' ? (
        <SaveDialog
          heading="Cần lưu khung khóa học trước"
          effects={['Phải lưu thay đổi của khung khóa học thì mới chỉnh sửa được bài học.', ...effects]}
          confirm="Lưu và mở bài"
          cancel="Ở lại"
          onConfirm={() => void saveAndOpen(open.lesson.id)}
          onClose={close}
        />
      ) : null}
      {open?.kind === 'discard' ? (
        <SaveDialog
          heading="Bỏ thay đổi?"
          effects={['Mọi thay đổi chưa lưu của nội dung khóa học sẽ mất.']}
          confirm="Bỏ thay đổi"
          cancel="Hủy"
          onConfirm={() => void discard()}
          onClose={close}
        />
      ) : null}
    </>
  )
}

function LeftOut({
  title,
  hint,
  lessons,
  onRestore,
}: {
  title: string
  hint: string
  lessons: ArchivedLesson[]
  onRestore: (lessonId: string) => void
}) {
  const id = useId()
  if (lessons.length === 0) return null
  return (
    <section aria-labelledby={id} className="mt-5 rounded-2xl border bg-card p-5">
      <h2 id={id} className="text-base leading-6 font-semibold">
        {title}
      </h2>
      <p className="mb-3 text-[13px] leading-5 text-muted-foreground">
        {hint}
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
                onClick={() => onRestore(lesson.id)}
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
