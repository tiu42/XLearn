import { useEffect, useEffectEvent, useRef, useState, useSyncExternalStore } from 'react'
import { ArrowLeft, ArrowRight, Maximize, Minimize } from 'lucide-react'

import { Button } from '@/components/ui/button'
import type { components } from '@/lib/api-client/client'
import { cn } from '@/lib/utils'

type Slide = components['schemas']['SlideLearnerView']

/**
 * SCR-L18: one slide at a time, as an image (Figma 330:14640). Slides only turn forward and
 * back by one, so whoever is on the last slide has passed them all. Arrow keys work anywhere
 * on the page.
 */
export function SlideViewer({
  slides,
  slideNo,
  onSlideChange,
  onReload,
}: {
  slides: Slide[]
  /** From 1. */
  slideNo: number
  onSlideChange: (slideNo: number) => void
  /** Asks for new image addresses: they expire after a few hours. */
  onReload: () => Promise<unknown>
}) {
  const viewerRef = useRef<HTMLDivElement>(null)
  const fullscreen = useFullscreen(viewerRef)
  const slide = slides[slideNo - 1]
  const nextImage = slides[slideNo]?.imageUrl
  const isFirst = slideNo === 1
  const isLast = slideNo === slides.length

  useEffect(() => {
    if (nextImage) new Image().src = nextImage
  }, [nextImage])

  const onKeyDown = useEffectEvent((event: KeyboardEvent) => {
    if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey)
      return
    // Arrows already mean something in fields, and the outline sheet covers the slides.
    if (
      event.target instanceof Element &&
      event.target.closest('input, textarea, select, [contenteditable], [role=dialog]')
    )
      return
    if (event.key === 'ArrowLeft' && !isFirst) onSlideChange(slideNo - 1)
    if (event.key === 'ArrowRight' && !isLast) onSlideChange(slideNo + 1)
  })
  useEffect(() => {
    const listener = (event: KeyboardEvent) => onKeyDown(event)
    window.addEventListener('keydown', listener)
    return () => window.removeEventListener('keydown', listener)
  }, [])

  return (
    <div
      ref={viewerRef}
      role="group"
      aria-label="Trình xem slide"
      className={cn(
        'relative flex flex-col overflow-hidden bg-subtle',
        fullscreen.active ? 'h-full' : 'rounded-[10px] border',
      )}
    >
      <div
        className={cn(
          'flex items-center justify-center',
          fullscreen.active ? 'min-h-0 flex-1 p-2' : 'aspect-video p-2 sm:px-7 sm:py-4',
        )}
      >
        <SlideImage key={slide.imageUrl} slide={slide} onReload={onReload} />
      </div>
      {/* Full screen: over the slide, and out of sight until the pointer or Tab gets there.
          Touch screens cannot hover, so the bar stays below the slide. */}
      <div
        // A clicked button would keep the focus, and the next arrow key would bring the bar back.
        onMouseDown={(event) => event.preventDefault()}
        className={cn(
          'flex min-h-16 flex-wrap items-center gap-x-3 gap-y-2 border-t bg-surface px-4 py-2.5',
          fullscreen.active &&
            '[@media(hover:hover)]:absolute [@media(hover:hover)]:inset-x-0 [@media(hover:hover)]:bottom-0 [@media(hover:hover)]:not-hover:not-has-focus-visible:opacity-0 motion-safe:transition-opacity',
        )}
      >
        <Button
          variant="outline"
          size="s"
          className="bg-surface"
          disabled={isFirst}
          onClick={() => onSlideChange(slideNo - 1)}
        >
          <ArrowLeft />
          Trang trước
        </Button>
        <Button
          variant="outline"
          size="s"
          className="bg-surface"
          disabled={isLast}
          onClick={() => onSlideChange(slideNo + 1)}
        >
          Trang sau
          <ArrowRight />
        </Button>
        <p role="status" className="text-sm leading-[21px] text-text-secondary tabular-nums">
          Trang {slideNo}/{slides.length}
        </p>
        {fullscreen.supported ? (
          <Button
            variant="outline"
            size="s"
            className="ml-auto bg-surface"
            aria-label={fullscreen.active ? 'Thoát toàn màn hình' : 'Toàn màn hình'}
            onClick={fullscreen.toggle}
          >
            {fullscreen.active ? <Minimize /> : <Maximize />}
            <span className="max-sm:hidden">
              {fullscreen.active ? 'Thoát toàn màn hình' : 'Toàn màn hình'}
            </span>
          </Button>
        ) : null}
      </div>
    </div>
  )
}

function SlideImage({ slide, onReload }: { slide: Slide; onReload: () => Promise<unknown> }) {
  const [state, setState] = useState<'loading' | 'ready' | 'failed'>('loading')
  // A new address only when the old one expired; offline, the same one must be tried again.
  const [attempt, setAttempt] = useState(0)

  return (
    <>
      {state === 'failed' ? (
        <div role="alert" className="flex flex-col items-center gap-3 text-center text-sm">
          <p>Không tải được trang này. Kiểm tra kết nối mạng rồi thử lại.</p>
          <Button
            size="s"
            onClick={() => {
              setState('loading')
              void onReload().finally(() => setAttempt((n) => n + 1))
            }}
          >
            Thử lại
          </Button>
        </div>
      ) : (
        <img
          key={attempt}
          src={slide.imageUrl}
          // The words of the slide follow as text.
          alt=""
          onLoad={() => setState('ready')}
          onError={() => setState('failed')}
          className={cn(
            'max-h-full max-w-full rounded-md bg-white ring-1 ring-border',
            state === 'loading' && 'invisible',
          )}
        />
      )}
      <p className="sr-only whitespace-pre-line">{slide.textContent}</p>
    </>
  )
}

function useFullscreen(ref: React.RefObject<HTMLElement | null>) {
  const active = useSyncExternalStore(
    (onChange) => {
      document.addEventListener('fullscreenchange', onChange)
      return () => document.removeEventListener('fullscreenchange', onChange)
    },
    () => document.fullscreenElement !== null,
  )
  const toggle = () => {
    // The browser may refuse; the slides stay usable as they are.
    if (active) void document.exitFullscreen().catch(() => {})
    else void ref.current?.requestFullscreen().catch(() => {})
  }
  // Missing on iPhone.
  return { supported: document.fullscreenEnabled === true, active, toggle }
}
