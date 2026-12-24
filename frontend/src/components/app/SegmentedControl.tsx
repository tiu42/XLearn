import { useEffect, useLayoutEffect, useRef, type ReactNode } from 'react'

import { cn } from '@/lib/utils'

type SegmentedControlProps<T> = {
  label: string
  options: { value: T; label: string; content: ReactNode; iconOnly?: boolean }[]
  value: T
  onChange: (value: T) => void
  /** As wide as its buttons unless told otherwise. */
  className?: string
  /** Size and font of one button. */
  itemClassName?: string
}

/** Moves the thumb under the pressed button; the first time without animation. */
function placeThumb(group: HTMLElement, thumb: HTMLElement) {
  const active = group.querySelector<HTMLElement>('[aria-pressed="true"]')
  if (!active) return
  thumb.style.width = `${active.offsetWidth}px`
  thumb.style.height = `${active.offsetHeight}px`
  thumb.style.transform = `translate(${active.offsetLeft}px, ${active.offsetTop}px)`
  if (!thumb.dataset.placed) {
    void thumb.offsetWidth // apply the position before transitions are turned on
    thumb.dataset.placed = 'true'
  }
}

/** One choice out of a few, with a white thumb that slides to it (Figma tabs, 318:17418). */
export function SegmentedControl<T>({
  label,
  options,
  value,
  onChange,
  className,
  itemClassName,
}: SegmentedControlProps<T>) {
  const groupRef = useRef<HTMLDivElement>(null)
  const thumbRef = useRef<HTMLSpanElement>(null)

  // After every render: the labels (and so the widths) can change, not only the value.
  useLayoutEffect(() => {
    if (groupRef.current && thumbRef.current) placeThumb(groupRef.current, thumbRef.current)
  })

  // Widths also change without a render, when the web font loads or the tabs wrap.
  useEffect(() => {
    const group = groupRef.current
    const thumb = thumbRef.current
    if (!group || !thumb) return
    const observer = new ResizeObserver(() => placeThumb(group, thumb))
    observer.observe(group)
    return () => observer.disconnect()
  }, [])

  return (
    <div
      ref={groupRef}
      role="group"
      aria-label={label}
      className={cn('relative flex w-fit max-w-full flex-wrap gap-1 rounded-xl bg-subtle p-1', className)}
    >
      <span
        ref={thumbRef}
        aria-hidden
        className="absolute top-0 left-0 rounded-[9px] bg-surface shadow-sm ease-out motion-safe:data-placed:transition-[transform,width,height] motion-safe:data-placed:duration-200"
      />
      {options.map((option) => {
        const active = option.value === value
        return (
          <button
            key={option.label}
            type="button"
            aria-label={option.iconOnly ? option.label : undefined}
            title={option.iconOnly ? option.label : undefined}
            aria-pressed={active}
            onClick={() => onChange(option.value)}
            className={cn(
              'relative flex h-9 items-center justify-center rounded-[9px] transition-colors duration-200 outline-none focus-visible:ring-3 focus-visible:ring-ring/50',
              active ? 'text-foreground' : 'text-text-secondary hover:text-foreground',
              itemClassName,
            )}
          >
            {option.content}
          </button>
        )
      })}
    </div>
  )
}
