import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

/** "Nộp bài và kết thúc?" (UC-11 step 5; Figma 365:22627). */
export function SubmitExamDialog({
  open,
  onOpenChange,
  answered,
  unanswered,
  flagged,
  error,
  submitting,
  onSubmit,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  answered: number
  /** Positions of the questions without an answer. */
  unanswered: number[]
  flagged: number
  error: string | null
  submitting: boolean
  onSubmit: () => void
}) {
  const stats: [number, string, string][] = [
    [answered, 'Đã trả lời', 'bg-success-subtle'],
    [unanswered.length, 'Chưa trả lời', 'bg-warning-subtle'],
    [flagged, 'Đánh dấu xem lại', 'bg-subtle'],
  ]
  return (
    <AlertDialog open={open} onOpenChange={(next) => !submitting && onOpenChange(next)}>
      <AlertDialogContent className="w-[520px]">
        <AlertDialogTitle>Nộp bài và kết thúc?</AlertDialogTitle>
        <dl className="flex gap-2.5">
          {stats.map(([count, label, tone]) => (
            <div key={label} className={cn('flex min-w-0 flex-1 flex-col gap-0.5 rounded-xl px-3.5 py-3', tone)}>
              <dt className="order-2 text-[13px] leading-5 text-text-secondary">{label}</dt>
              <dd className="order-1 text-lg leading-[26px] font-semibold tracking-[-0.18px] tabular-nums">
                {count}
              </dd>
            </div>
          ))}
        </dl>
        <AlertDialogDescription className="text-[13px] leading-5">
          {unanswered.length ? `Câu chưa trả lời: ${unanswered.join(', ')}. ` : ''}
          Sau khi nộp bạn không sửa được bài làm.
        </AlertDialogDescription>
        {error ? (
          <p role="alert" className="text-[13px] leading-5 text-primary-700">
            {error}
          </p>
        ) : null}
        <AlertDialogFooter>
          <AlertDialogCancel asChild>
            <Button variant="outline" size="m" className="border-input bg-surface" disabled={submitting}>
              Quay lại làm
            </Button>
          </AlertDialogCancel>
          <Button size="m" disabled={submitting} onClick={onSubmit}>
            {submitting ? 'Đang nộp…' : 'Nộp và kết thúc'}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
