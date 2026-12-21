import { useRef, useState } from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import { CircleAlert, CircleCheck, Eye } from 'lucide-react'
import { useForm } from 'react-hook-form'

import { Breadcrumb } from '@/components/app/Breadcrumb'
import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { Pill } from '@/components/app/course/Pill'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { ApiError, errorMessage } from '@/lib/problem'

import { authoringCourseQuery, useSaveCourse, type CourseStatus, type LoadedCourse } from './api'
import { CourseActionsMenu } from './CourseActionsMenu'
import { CourseForm } from './CourseForm'
import { CoursePreview } from './CoursePreview'
import { CoverField } from './CoverField'
import { courseSchema, showServerErrors, toPatch, toValues, type CourseValues } from './form'
import { STATUS_LABEL, STATUS_TONE, updatedLabel } from './format'
import { LeaveGuard } from './LeaveGuard'
import { SaveFailedToast } from './SaveFailedToast'
import { useCoverDraft } from './use-cover-draft'
import { usePreview } from './use-preview'
import { useSaveFailure } from './use-save-failure'

/** Just created: 'cover-failed' when the draft was saved but not its image. */
export type CourseCreated = 'ok' | 'cover-failed'

const PREVIEW_NOTICE: Record<CourseStatus, string> = {
  DRAFT: 'Khóa là bản nháp, người học chưa thấy trang này.',
  PUBLISHED: 'Đây là trang người học thấy trước khi tham gia.',
  ARCHIVED: 'Khóa đang lưu trữ, không còn hiện trong danh mục.',
}

/** Someone else saved the course first. */
const isConflict = (error: Error | null) =>
  error instanceof ApiError && error.code === 'PRECONDITION_FAILED'

const BackToCourses = () => <Link to="/teach/courses">Khóa học của tôi</Link>

/** SCR-I03 Chỉnh sửa khóa học (UC-15 steps 1 and 4). Figma 346:18949, "Thông tin" only. */
export function EditCoursePage({
  courseId,
  created,
}: {
  courseId: string
  created?: CourseCreated
}) {
  const query = useQuery(authoringCourseQuery(courseId))
  if (query.data) {
    return (
      <Editor
        // A new reading (after a conflict) starts the form again.
        key={query.dataUpdatedAt}
        initial={query.data}
        created={created}
        reload={() => void query.refetch()}
        reloading={query.isFetching}
      />
    )
  }
  if (!query.isError) return <Skeleton />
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
  created,
  reload,
  reloading,
}: {
  initial: LoadedCourse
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
  const deleted = useRef(false)
  const preview = usePreview()
  const { failure, clear, showInvalid, showError } = useSaveFailure()
  const [notice, setNotice] = useState(created === 'ok' ? 'Đã tạo khóa học.' : null)

  const submit = form.handleSubmit((values) => {
    setNotice(null)
    clear()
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
  }, showInvalid)

  /** Stays in the preview when all is well; else back to the form, at what is wrong. */
  async function saveFromPreview() {
    if (!(await form.trigger())) preview.close()
    await submit()
  }

  const conflict = isConflict(save.error)
  const learners =
    course.learnerCount > 0 ? `${course.learnerCount} người học` : 'Chưa có người học'

  return (
    <form noValidate onSubmit={(e) => void submit(e)}>
      <SaveFailedToast failure={failure} onClose={clear} />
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
      <LeaveGuard isDirty={() => isDirty && !deleted.current} />
      <Breadcrumb parent={<BackToCourses />} current={course.title} />
      <div className="flex flex-wrap items-start justify-between gap-x-4">
        <PageHeader
          title="Chỉnh sửa khóa học"
          description={
            <span className="mt-2 flex flex-wrap items-center gap-2.5 text-[13px]">
              <Pill tone={STATUS_TONE[course.status]}>{STATUS_LABEL[course.status]}</Pill>
              {course.code} · {learners} · Cập nhật {updatedLabel(course.updatedAt)}
            </span>
          }
        />
        <div className="mb-6 flex items-center gap-3">
          <p role="status" className="flex items-center gap-1.5 text-[13px] text-success">
            {notice && !isDirty ? (
              <>
                <CircleCheck aria-hidden className="size-4" />
                {notice}
              </>
            ) : null}
          </p>
          <CourseActionsMenu
            course={course}
            canDelete={course.canDelete}
            onDone={(next) => {
              if (next) {
                setLoaded(next)
                setNotice(
                  next.course.status === 'ARCHIVED' ? 'Đã lưu trữ.' : 'Đã khôi phục khóa học.',
                )
                return
              }
              deleted.current = true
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
          <Button type="submit" size="m" disabled={save.isPending || !isDirty}>
            {save.isPending ? 'Đang lưu…' : 'Lưu thay đổi'}
          </Button>
        </div>
      </div>

      {created === 'cover-failed' && !course.coverUrl && !cover.isDirty ? (
        <Alert variant="warning" className="mb-5">
          <CircleAlert />
          <AlertDescription className="text-[13px] leading-5">
            Đã tạo khóa học nhưng chưa lưu được ảnh bìa. Hãy chọn lại ảnh.
          </AlertDescription>
        </Alert>
      ) : null}
      {conflict ? (
        <Alert variant="warning" className="mb-5">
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
function Skeleton() {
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
