import { cn } from '@/lib/utils'

const TONES = { brand: 'bg-primary', success: 'bg-success', warning: 'bg-warning' }

/** Figma Progress (59:56), with the percentage on the right, or `text` instead. */
export function ProgressBar({
  label,
  pct,
  text,
  tone = 'brand',
  trackClassName = 'bg-subtle',
  className,
}: {
  label: string
  pct: number
  text?: string
  tone?: keyof typeof TONES
  trackClassName?: string
  className?: string
}) {
  // Never round up to 100 % while something is left.
  const shown = pct >= 100 ? 100 : Math.min(99, Math.round(pct))
  return (
    <div className={cn('flex items-center gap-2.5', className)}>
      <div
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={shown}
        className={cn('h-1.5 min-w-0 flex-1 overflow-hidden rounded-full', trackClassName)}
      >
        <div className={cn('h-full rounded-full', TONES[tone])} style={{ width: `${pct}%` }} />
      </div>
      <span className="min-w-10 shrink-0 text-right text-[13px] leading-5 font-semibold">
        {text ?? `${shown}%`}
      </span>
    </div>
  )
}
