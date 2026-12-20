import { useNavigate } from '@tanstack/react-router'

import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { errorMessage } from '@/lib/problem'

import { useStartExamAttempt, type ExamLearnerView } from './api'

/**
 * "Bắt đầu làm bài?" (UC-11 step 1; Figma 365:22525). Asked on the exam detail, not over the
 * attempt as Figma draws it: the paper is drawn only once the candidate confirms (20/12/2026).
 */
export function StartExamDialog({
  exam,
  open,
  onOpenChange,
}: {
  exam: ExamLearnerView
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const navigate = useNavigate()
  const start = useStartExamAttempt(exam.id)
  const begin = () =>
    start.mutate(undefined, {
      onSuccess: (attempt) =>
        void navigate({
          to: '/exams/$examId/attempts/$attemptId',
          params: { examId: exam.id, attemptId: attempt.id },
        }),
    })
  const busy = start.isPending || start.isSuccess

  return (
    <AlertDialog
      open={open}
      onOpenChange={(next) => {
        if (busy) return
        if (!next) start.reset()
        onOpenChange(next)
      }}
    >
      <AlertDialogContent>
        <AlertDialogTitle>Bắt đầu làm bài?</AlertDialogTitle>
        <AlertDialogDescription>
          Đồng hồ {exam.durationMinutes} phút bắt đầu chạy ngay khi bạn bấm Bắt đầu và không dừng
          lại khi thoát. Đây là lượt {Math.min(exam.attemptsUsed + 1, exam.maxAttempts)} /{' '}
          {exam.maxAttempts}.
        </AlertDialogDescription>
        {start.isError ? (
          <p role="alert" className="text-[13px] leading-5 text-primary-700">
            {errorMessage(start.error)}
          </p>
        ) : null}
        <AlertDialogFooter>
          <AlertDialogCancel asChild>
            <Button variant="outline" size="m" className="border-input bg-surface" disabled={busy}>
              Để sau
            </Button>
          </AlertDialogCancel>
          <Button size="m" disabled={busy} onClick={begin}>
            {busy ? 'Đang bắt đầu…' : 'Bắt đầu'}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
