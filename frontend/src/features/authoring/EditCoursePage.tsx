import { useRef, useState } from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import { CircleAlert, Eye } from 'lucide-react'
import { useForm } from 'react-hook-form'

import { AttachmentsEditor } from '@/features/attachments/AttachmentsEditor'
import { EmptyState } from '@/components/app/EmptyState'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { isTrainingManager, type Me } from '@/features/auth/api'
import { ApiError, errorMessage } from '@/lib/problem'

import {
  authoringCourseQuery,
  readCourseAgain,
  useSaveCourse,
  useSetInstructors,
  type LoadedCourse,
} from './api'
import { CourseActionsMenu } from './CourseActionsMenu'
import { CourseForm } from './CourseForm'
import { CoursePreview } from './CoursePreview'
import { CourseHeader } from './CourseHeader'
import { CoverField } from './CoverField'
import { courseSchema, showServerErrors, toPatch, toValues, type CourseValues } from './form'
import { PREVIEW_NOTICE } from './format'
import { InstructorsDialog } from './InstructorsDialog'
import { LeaveGuard } from './LeaveGuard'
import { PublishButton } from './publishing/PublishButton'
import { SaveFailedToast } from './SaveFailedToast'
import { useCoverDraft } from './use-cover-draft'
import { usePreview } from './use-preview'
import { useSaveFailure } from './use-save-failure'

/** Just created: 'cover-failed' when the draft was saved but not its image. */
export type CourseCreated = 'ok' | 'cover-failed' | 'duplicated'

const CREATED_NOTICE: Partial<Record<CourseCreated, string>> = {
  ok: 'Đã tạo khóa học.',
  duplicated: 'Đã nhân bản khóa học.',
}

/** Someone else saved the course first. */
const isConflict = (error: Error | null) =>
  error instanceof ApiError && error.code === 'PRECONDITION_FAILED'

const BackToCourses = () => <Link to="/teach/courses">Khóa học của tôi</Link>

/** SCR-I03 Chỉnh sửa khóa học (UC-15 steps 1 and 4). Figma 346:18949, "Thông tin" only. */
export function EditCoursePage({
  courseId,
  me,
  created,
}: {
  courseId: string
  me: Me
  created?: CourseCreated
}) {
  const query = useQuery(authoringCourseQuery(courseId))
  if (query.data) {
    return (
      <Editor
        // A new reading (after a conflict) starts the form again.
        key={query.dataUpdatedAt}
        initial={query.data}
        me={me}
        created={created}
        reload={() => void query.refetch()}
        reloading={query.isFetching}
      />
    )
  }
  if (!query.isError) return <EditCourseSkeleton />
  const missing = query.error instanceof ApiError && [400, 404].includes(query.error.status)
  return missing ? (
    <EmptyState
      title="Không tìm thấy khóa học"
      description="Khóa học không tồn tại, đã bị xóa hoặc bạn không phụ trách khóa này."
      action={
        <Button asChild size="m">
          <BackToCourses />
        </Button>
      }
    />
  ) : (
    <EmptyState
      title="Không tải được khóa học"
      description="Kiểm tra kết nối mạng rồi thử lại."
      action={
        <Button size="m" onClick={() => void query.refetch()}>
          Thử lại
        </Button>
      }
    />
  )
}

function Editor({
  initial,
  me,
  created,
  reload,
  reloading,
}: {
  initial: LoadedCourse
  me: Me
  created?: CourseCreated
  reload: () => void
  reloading: boolean
}) {
  const navigate = useNavigate()
  const [{ course, etag }, setLoaded] = useState(initial)
  const save = useSaveCourse(course.id)
  const cover = useCoverDraft(course.coverUrl)
  const form = useForm<CourseValues>({
    resolver: zodResolver(courseSchema),
    defaultValues: toValues(course),
  })
  const isDirty = form.formState.isDirty || cover.isDirty
  /** Deleted, or no longer the user's: nothing left to save. */
  const gone = useRef(false)
  const [changingInstructors, setChangingInstructors] = useState(false)
  const setInstructors = useSetInstructors(course.id)
  const preview = usePreview()
  const { failure, clear, showInvalid, showError } = useSaveFailure()
  /** Of the toast, when it was not saving that failed. */
  const [failedAt, setFailedAt] = useState<string>()
  const locked = course.publishRequest?.status === 'PENDING'
  const [notice, setNotice] = useState((created && CREATED_NOTICE[created]) ?? null)

  const submit = form.handleSubmit((values) => {
    setNotice(null)
    clear()
    setFailedAt(undefined)
    const patch = toPatch(course, values)
    if (Object.keys(patch).length === 0 && !cover.isDirty) {
      form.reset(toValues(course)) // only spaces, say
      return
    }
    save.mutate(
      { patch, etag, cover: cover.change },
      {
        onSuccess: (next) => {
          setLoaded(next)
          form.reset(toValues(next.course))
          if (next.coverError) {
            preview.close()
            showError(next.coverError) // the image is still to save
            return
          }
          cover.reset()
          setNotice('Đã lưu thay đổi.')
        },
        onError: (error) => {
          preview.close()
          // A conflict has its own notice, at the top, with the way out of it.
          if (isConflict(error)) return window.scrollTo({ top: 0 })
          showServerErrors(form, error)
          showError(error)
        },
      },
    )
  }, (errors) => {
    setFailedAt(undefined)
    showInvalid(errors)
  })

  /** Published, sent, withdrawn or rejected: the course has a new version to save on top of. */
  async function published(message: string) {
    clear()
    try {
      const next = await readCourseAgain(course.id)
      setLoaded(next)
      form.reset(toValues(next.course), { keepDirtyValues: true })
      setNotice(message)
    } catch {
      reload()
    }
  }

  /** Stays in the preview when all is well; else back to the form, at what is wrong. */
  async function saveFromPreview() {
    if (!(await form.trigger())) preview.close()
    await submit()
  }

  const conflict = isConflict(save.error)

  return (
    <form noValidate onSubmit={(e) => void submit(e)}>
      <SaveFailedToast failure={failure} title={failedAt} onClose={clear} />
      {preview.isOpen ? (
        <CoursePreview
          courseId={course.id}
          values={form.getValues()}
          coverUrl={cover.url}
          notice={
            isDirty
              ? 'Có thay đổi chưa lưu, người học chưa thấy.'
              : (notice ?? PREVIEW_NOTICE[course.status])
          }
          onBack={preview.back}
          saveButton={
            <Button
              size="s"
              disabled={save.isPending || !isDirty}
              onClick={() => void saveFromPreview()}
            >
              {save.isPending ? 'Đang lưu…' : 'Lưu thay đổi'}
            </Button>
          }
        />
      ) : null}
      {changingInstructors ? (
        <InstructorsDialog
          instructors={course.instructors}
          me={me}
          saving={setInstructors.isPending}
          error={setInstructors.error}
          onClose={() => setChangingInstructors(false)}
          onSave={(input, left) =>
            setInstructors.mutate(
              { ...input, etag },
              {
                onSuccess: (next) => {
                  if (left) {
                    gone.current = true
                    void navigate({ to: '/teach/courses', replace: true })
                    return
                  }
                  // What is typed in the form stays: it does not hold the instructors.
                  setLoaded(next)
                  setChangingInstructors(false)
                  setNotice('Đã đổi giảng viên phụ trách.')
                },
              },
            )
          }
        />
      ) : null}
      <LeaveGuard isDirty={() => isDirty && !gone.current} />
      <CourseHeader course={course} notice={isDirty ? null : notice}>
        <CourseActionsMenu
          course={course}
          canDelete={course.canDelete}
          owner={course.myRole === 'OWNER'}
          canDuplicate={isTrainingManager(me)}
          hasUnsavedChanges={isDirty}
          onDone={(next) => {
            if (next) {
              setLoaded(next)
              setNotice(
                next.course.status === 'ARCHIVED' ? 'Đã lưu trữ.' : 'Đã khôi phục khóa học.',
              )
              return
            }
            gone.current = true
            void navigate({ to: '/teach/courses', replace: true })
          }}
        />
        <Button
          id={preview.buttonId}
          type="button"
          variant="outline"
          size="m"
          className="border-input bg-surface"
          onClick={preview.open}
        >
          <Eye aria-hidden />
          Xem trước
        </Button>
        {/* While a request waits, only the owner has something left to change here. */}
        {locked && course.myRole !== 'OWNER' ? null : (
          <Button
            type="submit"
            size="m"
            variant="outline"
            className="border-input bg-surface"
            disabled={save.isPending || !isDirty}
          >
            {save.isPending ? 'Đang lưu…' : 'Lưu thay đổi'}
          </Button>
        )}
        <PublishButton
          course={course}
          hasUnsavedChanges={isDirty}
          onDone={(message) => void published(message)}
          onError={(error) => {
            setFailedAt('Chưa xuất bản được')
            showError(error)
          }}
        />
      </CourseHeader>

      {created === 'cover-failed' && !course.coverUrl && !cover.isDirty ? (
        <Alert variant="warning" className="mb-5" dismissible>
          <CircleAlert />
          <AlertDescription className="text-[13px] leading-5">
            Đã tạo khóa học nhưng chưa lưu được ảnh bìa. Hãy chọn lại ảnh.
          </AlertDescription>
        </Alert>
      ) : null}
      {conflict ? (
        <Alert variant="warning" className="mb-5" dismissible>
          <CircleAlert />
          <AlertDescription className="flex flex-wrap items-center gap-x-4 gap-y-2 text-[13px] leading-5">
            {errorMessage(save.error)}
            <Button
              type="button"
              variant="outline"
              size="s"
              className="bg-surface"
              disabled={reloading}
              onClick={reload}
            >
              Tải bản mới nhất
            </Button>
          </AlertDescription>
        </Alert>
      ) : null}
      <CourseForm
        form={form}
        course={course}
        onChangeInstructors={
          course.canManageInstructors
            ? () => {
                setInstructors.reset()
                setChangingInstructors(true)
              }
            : undefined
        }
        ownerFields={course.myRole === 'OWNER'}
        locked={locked}
        attachments={
          <AttachmentsEditor
            owner={{ courseId: course.id }}
            initial={course.attachments}
            description="Hiện ở tab Tài liệu của trang khóa học; tự lưu khi thêm, đổi tên hay gỡ."
            onSaved={({ hasUnpublishedChanges = false }) =>
              setLoaded((loaded) => ({
                ...loaded,
                course: { ...loaded.course, hasUnpublishedChanges },
              }))
            }
          />
        }
        cover={
          <CoverField
            url={cover.url}
            busy={save.isPending}
            onPick={cover.pick}
            onRemove={cover.remove}
          />
        }
      />
    </form>
  )
}

/** 5.10: nothing at all during the first 300 ms. */
/** 5.10: nothing at all during the first 300 ms. */
export function EditCourseSkeleton() {
  return (
    <div
      role="status"
      aria-label="Đang tải khóa học"
      className="grid animate-in gap-5 delay-300 fill-mode-both fade-in-0 xl:grid-cols-[minmax(0,1fr)_360px]"
    >
      <div className="h-[560px] animate-pulse rounded-2xl border bg-subtle" />
      <div className="h-80 animate-pulse rounded-2xl border bg-subtle" />
    </div>
  )
}
