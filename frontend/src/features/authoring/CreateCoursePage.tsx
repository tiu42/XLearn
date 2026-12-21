import { useRef } from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import { Link, useNavigate } from '@tanstack/react-router'
import { Eye } from 'lucide-react'
import { useForm } from 'react-hook-form'

import { Breadcrumb } from '@/components/app/Breadcrumb'
import { PageHeader } from '@/components/app/PageHeader'
import { Button } from '@/components/ui/button'
import type { Me } from '@/features/auth/api'

import { useCreateCourse } from './api'
import { CourseForm } from './CourseForm'
import { NewCoursePreview } from './CoursePreview'
import { CoverField } from './CoverField'
import {
  courseSchema,
  EMPTY_COURSE,
  showServerErrors,
  toInput,
  type CourseValues,
} from './form'
import { LeaveGuard } from './LeaveGuard'
import { SaveFailedToast } from './SaveFailedToast'
import { useCoverDraft } from './use-cover-draft'
import { usePreview } from './use-preview'
import { useSaveFailure } from './use-save-failure'

/** SCR-I03 while creating (UC-15 steps 1 and 2): the same form as editing. */
export function CreateCoursePage({ me }: { me: Me }) {
  const navigate = useNavigate()
  const create = useCreateCourse()
  const form = useForm<CourseValues>({
    resolver: zodResolver(courseSchema),
    defaultValues: EMPTY_COURSE,
  })
  const { isDirty } = form.formState
  const saved = useRef(false)
  const { failure, clear, showInvalid, showError } = useSaveFailure()

  // Kept here until the course exists.
  const cover = useCoverDraft(null)
  const preview = usePreview()

  const busy = create.isPending || create.isSuccess
  const save = (values: CourseValues) =>
    create.mutate(
      { input: toInput(values), cover: cover.change ?? null },
      {
        onSuccess: ({ course, coverFailed }) => {
          saved.current = true
          void navigate({
            to: '/teach/courses/$courseId/edit',
            params: { courseId: course.id },
            state: { courseCreated: coverFailed ? 'cover-failed' : 'ok' },
            replace: true,
          })
        },
        onError: (error) => {
          preview.close()
          showServerErrors(form, error)
          showError(error)
        },
      },
    )

  async function saveFromPreview() {
    if (!(await form.trigger())) preview.close()
    await form.handleSubmit(save, showInvalid)()
  }

  return (
    <form noValidate onSubmit={(e) => void form.handleSubmit(save, showInvalid)(e)}>
      <SaveFailedToast failure={failure} onClose={clear} />
      {preview.isOpen ? (
        <NewCoursePreview
          values={form.getValues()}
          coverUrl={cover.url}
          instructor={{
            id: me.id,
            fullName: me.displayName,
            departmentName: me.departmentName ?? null,
          }}
          notice="Khóa chưa được tạo."
          onBack={preview.back}
          saveButton={
            <Button size="s" disabled={busy} onClick={() => void saveFromPreview()}>
              {busy ? 'Đang tạo…' : 'Tạo khóa học'}
            </Button>
          }
        />
      ) : null}
      <LeaveGuard isDirty={() => (isDirty || cover.isDirty) && !saved.current} />
      <Breadcrumb
        parent={<Link to="/teach/courses">Khóa học của tôi</Link>}
        current="Tạo khóa học"
      />
      <div className="flex flex-wrap items-start justify-between gap-x-4">
        <PageHeader
          title="Tạo khóa học"
          description="Khóa mới là bản nháp, người học chưa thấy."
        />
        <div className="mb-6 flex gap-3">
          <Button asChild variant="outline" size="m" className="border-input bg-surface">
            <Link to="/teach/courses">Hủy</Link>
          </Button>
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
          <Button type="submit" size="m" disabled={busy}>
            {busy ? 'Đang tạo…' : 'Tạo khóa học'}
          </Button>
        </div>
      </div>
      <CourseForm
        form={form}
        cover={
          <CoverField
            url={cover.url}
            busy={busy}
            onPick={cover.pick}
            onRemove={cover.remove}
          />
        }
      />
    </form>
  )
}
