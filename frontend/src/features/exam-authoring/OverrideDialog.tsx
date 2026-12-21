import { useId, useState, type FormEvent } from 'react'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogBody,
  DialogClose,
  DialogContent,
  DialogFooter,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { FormField } from '@/features/auth/FormField'

import { useSetOverride, type AuthoringExam, type ExamCandidateRow } from './api'
import { examError } from './errors'

const MAX_ATTEMPTS = 5
const MAX_MINUTES = 240

const isWhole = (text: string, max: number) => /^\d+$/.test(text) && Number(text) <= max

/** Extra attempts and time of one candidate (Figma 350:19361). Replaces what they had. */
export function OverrideDialog({
  exam,
  candidate,
  onClose,
  onSaved,
}: {
  exam: AuthoringExam
  candidate: ExamCandidateRow
  onClose: () => void
  onSaved: () => void
}) {
  const uid = useId()
  const save = useSetOverride(exam.id)
  const [attempts, setAttempts] = useState(String(candidate.extraAttempts))
  const [minutes, setMinutes] = useState(String(candidate.extraMinutes))
  const [reason, setReason] = useState('')
  const [checked, setChecked] = useState(false)
  const badAttempts = !isWhole(attempts, MAX_ATTEMPTS)
  const badMinutes = !isWhole(minutes, MAX_MINUTES)
  const noReason = reason.trim() === ''

  function submit(event: FormEvent) {
    event.preventDefault()
    setChecked(true)
    if (badAttempts || badMinutes || noReason || save.isPending) return
    save.mutate(
      {
        userId: candidate.user.id,
        extraAttempts: Number(attempts),
        extraMinutes: Number(minutes),
        reason: reason.trim(),
      },
      { onSuccess: onSaved },
    )
  }

  return (
    <Dialog open onOpenChange={(open) => !open && !save.isPending && onClose()}>
      <DialogContent title="Cấp thêm lượt và thời gian" className="w-[520px]">
        <form noValidate onSubmit={submit} className="flex min-h-0 flex-col">
          <DialogBody>
            <p className="text-sm leading-[21px]">
              <span className="font-semibold">{candidate.user.fullName}</span>
              <span className="block text-[13px] leading-5 text-muted-foreground">
                Đã dùng {candidate.attempts.length}/{candidate.maxAttempts} lượt. Kỳ thi cho{' '}
                {exam.maxAttempts} lượt, mỗi lượt {exam.durationMinutes} phút.
              </span>
              {candidate.overrideReason ? (
                <span className="block text-[13px] leading-5 text-muted-foreground">
                  Lý do lần trước: {candidate.overrideReason}
                </span>
              ) : null}
            </p>
            <div className="grid gap-4 sm:grid-cols-2">
              <FormField
                id={`${uid}-attempts`}
                label="Số lượt thêm"
                error={checked && badAttempts ? `Nhập từ 0 đến ${MAX_ATTEMPTS}.` : undefined}
                hint="Cộng vào số lần làm."
              >
                <Input
                  id={`${uid}-attempts`}
                  inputMode="numeric"
                  value={attempts}
                  aria-invalid={checked && badAttempts}
                  onChange={(event) => setAttempts(event.target.value.trim())}
                />
              </FormField>
              <FormField
                id={`${uid}-minutes`}
                label="Số phút thêm"
                error={checked && badMinutes ? `Nhập từ 0 đến ${MAX_MINUTES}.` : undefined}
                hint="Cho mỗi lượt, cả lượt đang làm."
              >
                <Input
                  id={`${uid}-minutes`}
                  inputMode="numeric"
                  value={minutes}
                  aria-invalid={checked && badMinutes}
                  onChange={(event) => setMinutes(event.target.value.trim())}
                />
              </FormField>
            </div>
            <FormField
              id={`${uid}-reason`}
              label="Lý do"
              error={checked && noReason ? 'Nhập lý do.' : undefined}
              hint="Được ghi vào nhật ký."
            >
              <Textarea
                id={`${uid}-reason`}
                rows={3}
                className="min-h-20"
                maxLength={300}
                value={reason}
                aria-invalid={checked && noReason}
                onChange={(event) => setReason(event.target.value)}
              />
            </FormField>
            <p className="text-[13px] leading-5 text-muted-foreground">
              Kỳ thi đóng thì bài vẫn tự nộp, dù còn thời gian thêm.
            </p>
            {save.isError ? (
              <p role="alert" className="text-[13px] leading-5 text-destructive">
                {examError(save.error)}
              </p>
            ) : null}
          </DialogBody>
          <DialogFooter>
            <DialogClose asChild>
              <Button
                type="button"
                variant="outline"
                size="m"
                className="border-input bg-surface"
                disabled={save.isPending}
              >
                Hủy
              </Button>
            </DialogClose>
            <Button type="submit" size="m" disabled={save.isPending}>
              {save.isPending ? 'Đang lưu…' : 'Lưu'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
