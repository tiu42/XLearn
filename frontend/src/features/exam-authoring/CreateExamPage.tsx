import { useRef } from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import { Link, useNavigate } from '@tanstack/react-router'
import { useForm } from 'react-hook-form'

import { Breadcrumb } from '@/components/app/Breadcrumb'
import { PageHeader } from '@/components/app/PageHeader'
import { Button } from '@/components/ui/button'
import { LeaveGuard } from '@/features/authoring/LeaveGuard'
import { SaveFailedToast } from '@/features/authoring/SaveFailedToast'
import { useSaveFailure } from '@/features/authoring/use-save-failure'

import { useCreateExam } from './api'
import { ExamForm } from './ExamForm'
import { EMPTY_EXAM, examSchema, showServerErrors, toSettings, type ExamValues } from './form'

/** UC-20 steps 1 and 2; the questions and the candidates come after, on their own pages. */
export function CreateExamPage() {
  const navigate = useNavigate()
  const create = useCreateExam()
  const form = useForm<ExamValues>({
    resolver: zodResolver(examSchema),
    defaultValues: EMPTY_EXAM,
  })
  const { isDirty } = form.formState
  const { failure, clear, showInvalid, showError } = useSaveFailure()
  const created = useRef(false)

  function send(values: ExamValues) {
    clear()
    create.mutate(
      { ...toSettings(values), courseId: values.courseId || null },
      {
        onSuccess: ({ exam }) => {
          created.current = true
          void navigate({
            to: '/teach/exams/$examId/questions',
            params: { examId: exam.id },
            replace: true,
          })
        },
        onError: (error) => {
          showServerErrors(form, error)
          showError(error)
        },
      },
    )
  }

  return (
    <form noValidate onSubmit={(event) => void form.handleSubmit(send, showInvalid)(event)}>
      <SaveFailedToast failure={failure} title="Chưa tạo được kỳ thi" onClose={clear} />
      <LeaveGuard isDirty={() => isDirty && !created.current} of="kỳ thi" />
      <Breadcrumb parent={<Link to="/teach/exams">Kỳ thi</Link>} current="Tạo kỳ thi" />
      <div className="flex flex-wrap items-start justify-between gap-x-4">
        <PageHeader
          title="Tạo kỳ thi"
          description="Kỳ thi mới là bản nháp. Bước tiếp theo là chọn câu hỏi và gán thí sinh."
        />
        <div className="mb-6 flex gap-3">
          <Button asChild variant="outline" size="m" className="border-input bg-surface">
            <Link to="/teach/exams">Hủy</Link>
          </Button>
          <Button type="submit" size="m" disabled={create.isPending}>
            {create.isPending ? 'Đang tạo…' : 'Tạo kỳ thi'}
          </Button>
        </div>
      </div>
      <ExamForm form={form} />
    </form>
  )
}
