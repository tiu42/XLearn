import type { ReactNode } from 'react'

import { EmptyState } from '@/components/app/EmptyState'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

/** The link at the top right of a card, e.g. "Xem tất cả". */
export const CARD_LINK =
  'shrink-0 rounded-sm text-sm leading-[21px] font-semibold text-primary-700 outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50'

/** A row of a card that is one link. */
export const ROW_LINK =
  'outline-none hover:bg-muted/50 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset'

export function HomeCard({
  title,
  action,
  className,
  children,
}: {
  title: string
  action?: ReactNode
  className?: string
  children: ReactNode
}) {
  return (
    <section
      aria-label={title}
      className={cn('overflow-hidden rounded-2xl border bg-card', className)}
    >
      <div className="flex items-center justify-between gap-3 px-5 pt-[18px] pb-3.5">
        <h2 className="text-base leading-6 font-semibold">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  )
}

export function CardNote({ children }: { children: ReactNode }) {
  return (
    <p className="border-t px-5 py-6 text-sm leading-[21px] text-muted-foreground">{children}</p>
  )
}

/** The main column, and a narrower one that goes under it on a small screen. */
export function HomeColumns({ main, side }: { main: ReactNode; side: ReactNode }) {
  return (
    <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
      <div className="flex min-w-0 flex-col gap-5">{main}</div>
      <div className="grid min-w-0 items-start gap-5 md:grid-cols-2 xl:grid-cols-1">{side}</div>
    </div>
  )
}

/** Nothing at all during the first 300 ms, as on the lists. */
export function HomeSkeleton() {
  return (
    <div
      role="status"
      aria-label="Đang tải trang chủ"
      className="animate-in delay-300 fill-mode-both fade-in-0"
    >
      <div className="mb-6 h-[66px] w-80 max-w-full animate-pulse rounded-xl bg-subtle" />
      <HomeColumns
        main={
          <>
            <div className="h-[232px] animate-pulse rounded-2xl bg-subtle" />
            <div className="h-72 animate-pulse rounded-2xl bg-subtle" />
          </>
        }
        side={<div className="h-72 animate-pulse rounded-2xl bg-subtle" />}
      />
    </div>
  )
}

export function HomeError({ onRetry }: { onRetry: () => void }) {
  return (
    <EmptyState
      title="Không tải được trang chủ"
      description="Kiểm tra kết nối mạng rồi thử lại."
      action={
        <Button size="m" onClick={onRetry}>
          Thử lại
        </Button>
      }
    />
  )
}
