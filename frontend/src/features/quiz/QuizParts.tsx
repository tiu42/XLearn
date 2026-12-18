import type { ReactNode } from 'react'

import { cn } from '@/lib/utils'

/** Title of every quiz page, and the line under it (Figma 412:23241). */
export function QuizTitle({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1 wrap-anywhere">
      <h1 className="text-2xl leading-9 font-bold tracking-[-0.48px]">{title}</h1>
      <p className="text-sm leading-[21px] text-muted-foreground" aria-live="polite">
        {children}
      </p>
    </div>
  )
}

export function SectionTitle({ children }: { children: ReactNode }) {
  return <h2 className="text-base leading-6 font-semibold">{children}</h2>
}

/** Label – value rows (Figma "Quiz/Info Row" 409:24482). */
export function InfoTable({ rows }: { rows: [label: string, value: ReactNode][] }) {
  return (
    <dl className="overflow-hidden rounded-xl border">
      {rows.map(([label, value]) => (
        <div
          key={label}
          className="flex gap-4 border-b bg-surface px-4 py-3 last:border-b-0 max-sm:flex-col max-sm:gap-0.5"
        >
          <dt className="shrink-0 text-[13px] leading-5 text-muted-foreground sm:w-[200px]">
            {label}
          </dt>
          <dd className="min-w-0 flex-1 text-sm leading-[21px] font-semibold">{value}</dd>
        </div>
      ))}
    </dl>
  )
}

/** A grey box with a note and its action (Figma 412:23295). */
export function ActionBox({
  title,
  description,
  action,
  tone = 'neutral',
}: {
  title: ReactNode
  description?: ReactNode
  action?: ReactNode
  tone?: 'neutral' | 'brand' | 'success'
}) {
  return (
    <div
      className={cn(
        'flex flex-wrap items-center gap-4 rounded-xl p-5',
        { neutral: 'bg-background', brand: 'bg-brand-subtle', success: 'bg-success-subtle' }[tone],
      )}
    >
      <div className="min-w-0 flex-1">
        <p className="text-sm leading-[21px] font-semibold">{title}</p>
        {description ? (
          <p className="mt-1 text-[13px] leading-5 text-text-secondary">{description}</p>
        ) : null}
      </div>
      {action}
    </div>
  )
}

/** A note set by the instructor, as in Figma's grey strip (328:15148). */
export function Note({ children }: { children: ReactNode }) {
  return (
    <p className="rounded-lg bg-subtle px-3 py-2.5 text-xs leading-[18px] text-text-secondary">
      {children}
    </p>
  )
}
