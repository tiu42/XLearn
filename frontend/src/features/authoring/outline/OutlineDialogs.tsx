import { useId, useState, type FormEvent } from 'react'

import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { Dialog, DialogBody, DialogClose, DialogContent, DialogFooter } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { FormField } from '@/features/auth/FormField'
import { errorMessage } from '@/lib/problem'

import { useChangeOutline, type OutlineChange, type OutlineLesson, type OutlineModule } from './api'

const MAX_TITLE = 250

/** One field: the name of a chapter or of a new lesson. */
export function NameDialog({
  courseId,
  heading,
  label,
  initial = '',
  confirm,
  toChange,
  onClose,
}: {
  courseId: string
  heading: string
  label: string
  initial?: string
  confirm: string
  toChange: (title: string) => OutlineChange
  onClose: () => void
}) {
  const id = useId()
  const change = useChangeOutline(courseId)
  const [title, setTitle] = useState(initial)
  const [error, setError] = useState<string>()

  function submit(event: FormEvent) {
    event.preventDefault()
    if (change.isPending) return
    const name = title.trim()
    if (!name) return setError(`Nhập ${label.toLowerCase()}.`)
    if (name === initial) return onClose()
    change.mutate(toChange(name), { onSuccess: onClose })
  }

  return (
    <Dialog open onOpenChange={(open) => !open && !change.isPending && onClose()}>
      <DialogContent title={heading} className="w-[480px]">
        <form noValidate onSubmit={submit}>
          <DialogBody>
            <FormField id={id} label={label} error={error}>
              <Input
                id={id}
                value={title}
                maxLength={MAX_TITLE}
                aria-invalid={Boolean(error)}
                aria-describedby={error ? `${id}-error` : undefined}
                onChange={(e) => {
                  setTitle(e.target.value)
                  setError(undefined)
                }}
              />
            </FormField>
            {change.isError ? (
              <p role="alert" className="text-[13px] leading-5 text-primary-700">
                {errorMessage(change.error)}
              </p>
            ) : null}
          </DialogBody>
          <DialogFooter>
            <DialogClose asChild>
              <Button type="button" variant="outline" size="m" className="border-input bg-surface">
                Hủy
              </Button>
            </DialogClose>
            <Button type="submit" size="m" disabled={change.isPending}>
              {change.isPending ? 'Đang lưu…' : confirm}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export type DeleteTarget = { module: OutlineModule } | { lesson: OutlineLesson }

/** UC-16 6a: what someone has studied is archived, the rest is deleted. */
export function DeleteDialog({
  courseId,
  target,
  all,
  onClose,
}: {
  courseId: string
  target: DeleteTarget
  /** Every lesson of the course. */
  all: OutlineLesson[]
  onClose: () => void
}) {
  const change = useChangeOutline(courseId)
  const isModule = 'module' in target
  const lessons = isModule ? target.module.lessons : [target.lesson]
  const ids = new Set(lessons.map((l) => l.id))
  const studied = lessons.filter((l) => l.hasLearners).length
  const dependents = all.filter(
    (l) => !ids.has(l.id) && l.prerequisiteLessonId && ids.has(l.prerequisiteLessonId),
  )
  const archives = !isModule && studied > 0

  const effects = [
    isModule && lessons.length > 0 && `${lessons.length} bài trong chương sẽ bị xóa cùng.`,
    isModule &&
      studied > 0 &&
      `${studied} bài đã có người học sẽ được lưu trữ thay vì xóa, khôi phục được ở cuối trang.`,
    archives &&
      'Bài đã có người học nên được lưu trữ, không xóa hẳn. Người học không thấy bài nữa; bạn khôi phục được ở cuối trang.',
    !archives && 'Phần bị xóa không khôi phục được từ giao diện.',
    dependents.length > 0 &&
      `${dependents.map((l) => `“${l.title}”`).join(', ')} sẽ không còn bài điều kiện.`,
  ].filter(Boolean)

  return (
    <AlertDialog open onOpenChange={(open) => !open && !change.isPending && onClose()}>
      <AlertDialogContent>
        <AlertDialogTitle>
          {isModule ? 'Xóa chương?' : archives ? 'Lưu trữ bài học?' : 'Xóa bài học?'}
        </AlertDialogTitle>
        <AlertDialogDescription>
          <span className="mb-1 block font-semibold break-words text-foreground">
            {isModule ? target.module.title : target.lesson.title}
          </span>
          {effects.join(' ')}
        </AlertDialogDescription>
        {change.isError ? (
          <p role="alert" className="text-[13px] leading-5 text-primary-700">
            {errorMessage(change.error)}
          </p>
        ) : null}
        <AlertDialogFooter>
          <AlertDialogCancel asChild>
            <Button
              variant="outline"
              size="m"
              className="border-input bg-surface"
              disabled={change.isPending}
            >
              Hủy
            </Button>
          </AlertDialogCancel>
          <Button
            size="m"
            disabled={change.isPending}
            onClick={() =>
              change.mutate(
                isModule
                  ? { kind: 'deleteModule', moduleId: target.module.id }
                  : { kind: 'deleteLesson', lessonId: target.lesson.id },
                { onSuccess: onClose },
              )
            }
          >
            {change.isPending ? 'Đang xử lý…' : archives ? 'Lưu trữ' : 'Xóa'}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
