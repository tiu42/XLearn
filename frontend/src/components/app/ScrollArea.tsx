import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'

import { cn } from '@/lib/utils'

/** The thumb goes away this long after the last scroll. */
const HIDE_AFTER_MS = 900
const MIN_THUMB_PX = 32

/**
 * A thumb drawn over the content, so it takes no width. It shows while scrolling and while the
 * pointer is on the strip along the right edge; the native bar of the viewport is hidden.
 */
function OverlayScrollbar({
  viewport,
  className,
}: {
  viewport: HTMLElement | null
  className: string
}) {
  const thumbRef = useRef<HTMLDivElement>(null)
  const drag = useRef<{ y: number; top: number } | null>(null)
  const [overflowing, setOverflowing] = useState(false)
  const [scrolling, setScrolling] = useState(false)
  const [dragging, setDragging] = useState(false)

  useEffect(() => {
    if (!viewport) return
    const isPage = viewport === document.documentElement
    const target = isPage ? window : viewport
    let timer: number | undefined

    const place = () => {
      const { clientHeight, scrollHeight, scrollTop } = viewport
      const range = scrollHeight - clientHeight
      setOverflowing(range > 1)
      const thumb = thumbRef.current
      if (!thumb || range <= 0) return
      const height = thumbHeight(viewport)
      thumb.style.height = `${height}px`
      thumb.style.transform = `translateY(${(scrollTop / range) * (clientHeight - height)}px)`
    }
    const onScroll = () => {
      place()
      setScrolling(true)
      window.clearTimeout(timer)
      timer = window.setTimeout(() => setScrolling(false), HIDE_AFTER_MS)
    }

    const observer = new ResizeObserver(place)
    observer.observe(viewport)
    const content = isPage ? document.body : viewport.firstElementChild
    if (content) observer.observe(content)
    target.addEventListener('scroll', onScroll, { passive: true })
    return () => {
      observer.disconnect()
      window.clearTimeout(timer)
      target.removeEventListener('scroll', onScroll)
    }
  }, [viewport])

  return (
    <div
      aria-hidden
      // Keeps the focus and the selection where they are.
      onMouseDown={(event) => event.preventDefault()}
      onWheel={(event) => {
        // The strip lies beside the viewport, not in it; the page scrolls by itself.
        if (!viewport || viewport === document.documentElement) return
        viewport.scrollBy({ top: event.deltaMode === 1 ? event.deltaY * 16 : event.deltaY })
      }}
      onPointerDown={(event) => {
        if (event.button !== 0 || !viewport || !thumbRef.current) return
        if (event.target === thumbRef.current) {
          event.currentTarget.setPointerCapture(event.pointerId)
          drag.current = { y: event.clientY, top: viewport.scrollTop }
          setDragging(true)
          return
        }
        const above = event.clientY < thumbRef.current.getBoundingClientRect().top
        viewport.scrollBy({ top: (above ? -0.9 : 0.9) * viewport.clientHeight, behavior: 'smooth' })
      }}
      onPointerMove={(event) => {
        if (!drag.current || !viewport) return
        const { clientHeight, scrollHeight } = viewport
        const perPixel = (scrollHeight - clientHeight) / (clientHeight - thumbHeight(viewport))
        viewport.scrollTo({ top: drag.current.top + (event.clientY - drag.current.y) * perPixel })
      }}
      onLostPointerCapture={() => {
        drag.current = null
        setDragging(false)
      }}
      className={cn(
        'group/bar inset-y-0 right-0 w-3 touch-none opacity-0 transition-opacity duration-200 hover:opacity-100 motion-reduce:transition-none pointer-coarse:pointer-events-none',
        (scrolling || dragging) && 'opacity-100',
        !overflowing && 'invisible',
        className,
      )}
    >
      <div
        ref={thumbRef}
        className="ml-auto w-2.5 rounded-full border-2 border-transparent bg-foreground/35 bg-clip-padding group-hover/bar:bg-foreground/55"
      />
    </div>
  )
}

function thumbHeight({ clientHeight, scrollHeight }: HTMLElement): number {
  return Math.min(clientHeight, Math.max(MIN_THUMB_PX, (clientHeight / scrollHeight) * clientHeight))
}

/** A frame that scrolls on its own; its height, or the most it may have, comes from className. */
export function ScrollArea({
  className,
  contentClassName,
  restorationId,
  focusKey,
  children,
}: {
  className?: string
  contentClassName?: string
  /** Names the frame for the router, which keeps or resets its position (main.tsx). */
  restorationId?: string
  /**
   * For the main content of a page: whenever this changes the frame takes the focus, unless
   * something else has it, so that Space and Page Down scroll it as they would the page.
   */
  focusKey?: string
  children: ReactNode
}) {
  const [viewport, setViewport] = useState<HTMLDivElement | null>(null)

  useEffect(() => {
    if (focusKey === undefined || !viewport) return
    if (document.activeElement === document.body) viewport.focus({ preventScroll: true })
  }, [viewport, focusKey])

  return (
    <div className={cn('relative flex flex-col', className)}>
      <div
        ref={setViewport}
        tabIndex={focusKey === undefined ? undefined : -1}
        data-scroll-restoration-id={restorationId}
        // relative: what is placed absolutely inside (sr-only text) must scroll along.
        // isolate: nothing inside (a sticky table head) may cover the thumb.
        className="relative isolate min-h-0 flex-1 overflow-y-auto outline-none [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
      >
        <div className={contentClassName}>{children}</div>
      </div>
      <OverlayScrollbar viewport={viewport} className="absolute z-[5]" />
    </div>
  )
}

/** The same thumb for the page itself. While mounted, the browser's own bar is hidden. */
export function PageScrollbar() {
  useLayoutEffect(() => {
    document.documentElement.classList.add('overlay-scrollbar')
    return () => document.documentElement.classList.remove('overlay-scrollbar')
  }, [])
  // Below dialogs and menus (z-50), above sticky headers.
  return <OverlayScrollbar viewport={document.documentElement} className="fixed z-40" />
}
