import type { ReactNode } from 'react'

import { cn } from '@/lib/utils'

import { ScrollArea } from './ScrollArea'

/** A page as high as the window: it stays still while the frames inside scroll on their own. */
export function FramePage({ className, children }: { className?: string; children: ReactNode }) {
  return (
    // The window less the padding of AppShell's main (py-7).
    <div className={cn('flex h-[calc(100svh-3.5rem)] min-h-[420px] flex-col', className)}>
      {children}
    </div>
  )
}

/** For the thead of a table in a ListFrame: stays in sight, above what the rows raise (z-10). */
export const STICKY_HEAD = 'sticky top-0 z-20 bg-subtle'

/** The card of a list in a FramePage: filters and page numbers stay, the rows scroll between. */
export function ListFrame({
  label,
  toolbar,
  footer,
  scrollKey,
  children,
}: {
  label: string
  toolbar: ReactNode
  footer?: ReactNode
  /** The rows start again from the top when this changes: another page, other filters. */
  scrollKey: string
  children: ReactNode
}) {
  return (
    <section
      aria-label={label}
      className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-2xl border bg-card"
    >
      <div className="flex shrink-0 flex-wrap items-center gap-3 px-5 py-4">{toolbar}</div>
      <ScrollArea key={scrollKey} className="min-h-0 flex-1 border-t">
        {children}
      </ScrollArea>
      {footer ? (
        <div className="shrink-0 border-t px-5 pb-4 [&>nav]:mt-0 [&>nav]:border-t-0">{footer}</div>
      ) : null}
    </section>
  )
}
