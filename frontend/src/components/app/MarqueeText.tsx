import { useState, type CSSProperties } from 'react'

import { cn } from '@/lib/utils'

const PX_PER_SECOND = 45

/**
 * One line of text, cut with "…" when too long; with the pointer on it, it runs to its end and
 * back so all of it can be read. Whoever prefers less motion gets the browser's tooltip.
 */
export function MarqueeText({ text, className }: { text: string; className?: string }) {
  const [shift, setShift] = useState(0)
  return (
    <span
      className={cn('block overflow-hidden', className)}
      onMouseEnter={(event) => {
        const box = event.currentTarget
        const hidden = (box.firstElementChild?.scrollWidth ?? 0) - box.clientWidth
        if (hidden <= 0) return
        if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) box.title = text
        else setShift(hidden)
      }}
      onMouseLeave={() => setShift(0)}
    >
      <span
        className={shift ? 'marquee block w-max whitespace-nowrap' : 'block truncate'}
        style={
          shift
            ? ({
                '--marquee-shift': `-${shift}px`,
                // The keyframes stand still for 30 % of the time.
                animationDuration: `${Math.max(1.5, shift / PX_PER_SECOND / 0.7).toFixed(2)}s`,
              } as CSSProperties)
            : undefined
        }
      >
        {text}
      </span>
    </span>
  )
}
