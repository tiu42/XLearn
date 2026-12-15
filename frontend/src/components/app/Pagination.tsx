import { Button } from '@/components/ui/button'

type PaginationProps = {
  page: number
  pageSize: number
  /** Rows on this page. */
  shown: number
  totalCount: number
  /** e.g. "khóa học" */
  unit: string
  busy?: boolean
  /** Leave out when there is no such page. */
  onPrevious?: () => void
  onNext?: () => void
}

const BUTTON =
  'bg-surface text-foreground disabled:bg-subtle disabled:text-muted-foreground disabled:opacity-100'

/** Figma "Phân trang" (380:22181). */
export function Pagination({
  page,
  pageSize,
  shown,
  totalCount,
  unit,
  busy,
  onPrevious,
  onNext,
}: PaginationProps) {
  const first = (page - 1) * pageSize + 1
  return (
    <nav
      aria-label="Phân trang"
      className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t pt-3 text-[13px] leading-5 text-muted-foreground"
    >
      <p aria-live="polite">
        {shown > 0
          ? `Hiển thị ${first}–${first + shown - 1} trong ${totalCount} ${unit}`
          : `Không còn ${unit} ở trang này`}
      </p>
      <div className="flex items-center gap-2">
        <Button
          variant="outline"
          size="s"
          className={BUTTON}
          disabled={!onPrevious || busy}
          onClick={onPrevious}
        >
          Trang trước
        </Button>
        <span className="min-w-20 text-center">
          Trang {page} / {Math.max(page, Math.ceil(totalCount / pageSize))}
        </span>
        <Button
          variant="outline"
          size="s"
          className={BUTTON}
          disabled={!onNext || busy}
          onClick={onNext}
        >
          Trang sau
        </Button>
      </div>
    </nav>
  )
}
