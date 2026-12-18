import type { ReactNode } from 'react'

import { cn } from '@/lib/utils'

const TONES = {
  neutral: 'border-border bg-surface text-text-secondary',
  brand: 'border-brand-border bg-brand-subtle text-primary-700',
  warning: 'border-warning/30 bg-warning-subtle text-warning',
  success: 'border-success/30 bg-success-subtle text-success',
  danger: 'border-primary-700 bg-primary-700 text-primary-foreground',
}

export function Pill({
  tone = 'neutral',
  children,
}: {
  tone?: keyof typeof TONES
  children: ReactNode
}) {
  return (
    <span
      className={cn(
        'inline-flex h-6 items-center rounded-full border px-2.5 text-xs font-medium whitespace-nowrap',
        TONES[tone],
      )}
    >
      {children}
    </span>
  )
}
