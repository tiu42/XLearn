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

const MAX_TITLE = 250

/** One field: the name of a chapter or of a new lesson. */
export function NameDialog({
  heading,
  label,
  initial = '',
  confirm,
  onSubmit,
  onClose,
}: {
  heading: string
  label: string
  initial?: string
  confirm: string
  onSubmit: (title: string) => void
  onClose: () => void
}) {
  const id = useId()
  const [title, setTitle] = useState(initial)
  const [error, setError] = useState<string>()

  function submit(event: FormEvent) {
    event.preventDefault()
    const name = title.trim()
    if (!name) return setError(`Nhập ${label.toLowerCase()}.`)
    if (name === initial) return onClose()
    onSubmit(name)
    onClose()
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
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
          </DialogBody>
          <DialogFooter>
            <DialogClose asChild>
              <Button type="button" variant="outline" size="m" className="border-input bg-surface">
                Hủy
              </Button>
            </DialogClose>
            <Button type="submit" size="m">
              {confirm}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

/** Before saving: what it takes away, and where it goes next. */
export function SaveDialog({
  heading,
  effects,
  confirm,
  cancel,
  onConfirm,
  onClose,
}: {
  heading: string
  /** One line each. */
  effects: string[]
  confirm: string
  cancel: string
  onConfirm: () => void
  onClose: () => void
}) {
  return (
    <AlertDialog open onOpenChange={(open) => !open && onClose()}>
      <AlertDialogContent>
        <AlertDialogTitle>{heading}</AlertDialogTitle>
        <AlertDialogDescription asChild>
          <div className="flex flex-col gap-1">
            {effects.map((effect) => (
              <p key={effect}>{effect}</p>
            ))}
          </div>
        </AlertDialogDescription>
        <AlertDialogFooter>
          <AlertDialogCancel asChild>
            <Button variant="outline" size="m" className="border-input bg-surface">
              {cancel}
            </Button>
          </AlertDialogCancel>
          <Button size="m" onClick={onConfirm}>
            {confirm}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
