import { useId, useState, type FormEvent, type ReactNode } from 'react'
import { CalendarClock, Ellipsis, UserMinus } from 'lucide-react'

import { formatDay, vnDay } from '@/components/app/course/format'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogBody,
  DialogClose,
  DialogContent,
  DialogFooter,
} from '@/components/ui/dialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { FormField } from '@/features/auth/FormField'
import { ApiError, errorMessage } from '@/lib/problem'

import { useRemoveLearner, useSetDueDate, type CourseLearner } from './api'

const ITEM = 'gap-2.5 px-2.5 py-2'
const MAX_REASON = 500

/** "⋯" of a learner: change the due date, take them off the course (UC-15 7e, 7f). */
export function LearnerActions({
  courseId,
  learner,
}: {
  courseId: string
  learner: CourseLearner
}) {
  const [open, setOpen] = useState<'due' | 'remove' | null>(null)
  const canSetDue = learner.type === 'ASSIGNED' && learner.status === 'ACTIVE'
  const close = () => setOpen(null)
  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon-lg" aria-label={`Thao tác với ${learner.fullName}`}>
            <Ellipsis className="size-5" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-60">
          <DropdownMenuItem className={ITEM} disabled={!canSetDue} onSelect={() => setOpen('due')}>
            <CalendarClock />
            {canSetDue
              ? 'Đổi hạn hoàn thành'
              : learner.status === 'COMPLETED'
                ? 'Đổi hạn (đã hoàn thành)'
                : 'Đổi hạn (chỉ cho người chỉ định)'}
          </DropdownMenuItem>
          <DropdownMenuItem
            variant="destructive"
            className={ITEM}
            onSelect={() => setOpen('remove')}
          >
            <UserMinus />
            Gỡ khỏi khóa
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      {open === 'due' ? (
        <DueDateDialog courseId={courseId} learner={learner} onClose={close} />
      ) : null}
      {open === 'remove' ? (
        <RemoveDialog courseId={courseId} learner={learner} onClose={close} />
      ) : null}
    </>
  )
}

type DialogProps = { courseId: string; learner: CourseLearner; onClose: () => void }

function SmallForm({
  title,
  learner,
  error,
  busy,
  submitLabel,
  disabled,
  onSubmit,
  onClose,
  children,
}: {
  title: string
  learner: CourseLearner
  error: Error | null
  busy: boolean
  submitLabel: string
  disabled?: boolean
  onSubmit: () => void
  onClose: () => void
  children: ReactNode
}) {
  return (
    <Dialog open onOpenChange={(open) => !open && !busy && onClose()}>
      <DialogContent title={title} className="w-[480px]">
        <form
          noValidate
          className="flex min-h-0 flex-col"
          onSubmit={(e: FormEvent) => {
            e.preventDefault()
            onSubmit()
          }}
        >
          <DialogBody>
            <p className="text-sm leading-[21px]">
              <span className="block font-semibold">{learner.fullName}</span>
              <span className="text-muted-foreground">
                {[learner.departmentName, `tiến độ ${Math.floor(learner.progressPct)}%`]
                  .filter(Boolean)
                  .join(' · ')}
              </span>
            </p>
            {children}
            {error ? (
              <p role="alert" className="text-[13px] leading-5 text-primary-700">
                {errorMessage(error)}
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
                disabled={busy}
              >
                Hủy
              </Button>
            </DialogClose>
            <Button type="submit" size="m" disabled={busy || disabled}>
              {busy ? 'Đang lưu…' : submitLabel}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

/** Figma 339:18023. */
function DueDateDialog({ courseId, learner, onClose }: DialogProps) {
  const id = useId()
  const save = useSetDueDate(courseId, learner.enrollmentId)
  const [dueDate, setDueDate] = useState(learner.dueDate ?? '')
  const today = vnDay(new Date())
  const past = dueDate !== '' && dueDate !== learner.dueDate && dueDate < today
  return (
    <SmallForm
      title="Đổi hạn hoàn thành"
      learner={learner}
      error={save.error}
      busy={save.isPending}
      submitLabel="Lưu hạn mới"
      disabled={dueDate === (learner.dueDate ?? '')}
      onSubmit={() => !past && save.mutate(dueDate || null, { onSuccess: onClose })}
      onClose={onClose}
    >
      <FormField
        id={id}
        label="Hạn hoàn thành"
        error={past ? 'Hạn hoàn thành không được ở quá khứ.' : undefined}
        hint={
          learner.dueDate
            ? `Hạn hiện tại: ${formatDay(learner.dueDate, true)}. Để trống để bỏ hạn.`
            : 'Hiện không có hạn.'
        }
      >
        <Input
          id={id}
          type="date"
          min={today}
          value={dueDate}
          aria-invalid={past}
          aria-describedby={past ? `${id}-error` : `${id}-hint`}
          onChange={(e) => setDueDate(e.target.value)}
        />
      </FormField>
    </SmallForm>
  )
}

/** Figma 339:17631. */
function RemoveDialog({ courseId, learner, onClose }: DialogProps) {
  const id = useId()
  const remove = useRemoveLearner(courseId, learner.enrollmentId)
  const [reason, setReason] = useState('')
  const [checked, setChecked] = useState(false)
  const length = reason.trim().length
  const problem =
    checked && length === 0
      ? 'Vui lòng nhập lý do gỡ người học.'
      : checked && length < 3
        ? 'Lý do cần ít nhất 3 ký tự.'
        : undefined
  return (
    <SmallForm
      title="Gỡ người học khỏi khóa?"
      learner={learner}
      error={remove.error}
      busy={remove.isPending}
      submitLabel="Gỡ khỏi khóa"
      // Already removed elsewhere: trying again cannot help.
      disabled={remove.error instanceof ApiError && remove.error.status === 409}
      onSubmit={() => {
        setChecked(true)
        if (length >= 3) remove.mutate(reason.trim(), { onSuccess: onClose })
      }}
      onClose={onClose}
    >
      <p className="text-sm leading-[21px] text-text-secondary">
        Người này không mở được bài và không tự đăng ký lại được nữa. Tiến độ, bài làm và chứng
        chỉ được giữ lại; chỉ định lại thì học tiếp từ đó.
      </p>
      <FormField id={id} label="Lý do" error={problem} hint={`${reason.length}/${MAX_REASON} ký tự.`}>
        <Textarea
          id={id}
          className="min-h-24"
          maxLength={MAX_REASON}
          value={reason}
          aria-invalid={Boolean(problem)}
          aria-describedby={problem ? `${id}-error` : `${id}-hint`}
          onChange={(e) => setReason(e.target.value)}
        />
      </FormField>
    </SmallForm>
  )
}
