import { EmptyState } from '@/components/app/EmptyState'
import { Button } from '@/components/ui/button'

export function LoadFailed({ onRetry }: { onRetry: () => void }) {
  return (
    <EmptyState
      title="Không tải được bài học"
      description="Kiểm tra kết nối mạng rồi thử lại."
      action={
        <Button size="m" onClick={onRetry}>
          Thử lại
        </Button>
      }
    />
  )
}

/** Nothing during the first 300 ms, like the lists (5.10). */
export function ContentSkeleton() {
  return (
    <div
      role="status"
      aria-label="Đang tải bài học"
      className="flex animate-in flex-col gap-4 delay-300 fill-mode-both fade-in-0"
    >
      <div className="h-9 w-2/3 animate-pulse rounded-md bg-subtle" />
      <div className="h-4 w-48 animate-pulse rounded-md bg-subtle" />
      <div className="h-64 animate-pulse rounded-xl bg-subtle" />
    </div>
  )
}
