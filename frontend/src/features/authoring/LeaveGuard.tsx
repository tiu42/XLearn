import { useBlocker } from '@tanstack/react-router'

import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'

/** Asks before leaving the page while `isDirty()`; closing the tab gets the browser's own. */
export function LeaveGuard({
  isDirty,
  of = 'khóa học',
  loses = `Các thay đổi chưa lưu của ${of} sẽ mất.`,
}: {
  isDirty: () => boolean
  /** What is being edited. */
  of?: string
  /** What leaving costs, when it is something else. */
  loses?: string
}) {
  const blocker = useBlocker({
    shouldBlockFn: ({ current, next }) => current.pathname !== next.pathname && isDirty(),
    enableBeforeUnload: isDirty,
    withResolver: true,
  })
  return (
    <AlertDialog
      open={blocker.status === 'blocked'}
      onOpenChange={(open) => !open && blocker.reset?.()}
    >
      <AlertDialogContent>
        <AlertDialogTitle>Rời trang khi chưa lưu?</AlertDialogTitle>
        <AlertDialogDescription>
          {loses}
        </AlertDialogDescription>
        <AlertDialogFooter>
          <Button
            variant="outline"
            size="m"
            className="border-input bg-surface"
            onClick={() => blocker.proceed?.()}
          >
            Rời trang
          </Button>
          <Button size="m" onClick={() => blocker.reset?.()}>
            Ở lại
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
