import type { FormEvent, ReactNode } from 'react'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogBody,
  DialogClose,
  DialogContent,
  DialogFooter,
} from '@/components/ui/dialog'
import { errorMessage } from '@/lib/problem'

/** The form of a department or a job title, over its list. */
export function OrgDialog({
  title,
  submitLabel,
  error,
  busy,
  onSubmit,
  onClose,
  children,
}: {
  title: string
  submitLabel: string
  error: Error | null
  busy: boolean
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
          onSubmit={(event: FormEvent) => {
            event.preventDefault()
            if (!busy) onSubmit()
          }}
        >
          <DialogBody>
            {children}
            {error ? (
              <p role="alert" className="text-[13px] leading-5 text-destructive">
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
            <Button type="submit" size="m" disabled={busy}>
              {busy ? 'Đang lưu…' : submitLabel}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
