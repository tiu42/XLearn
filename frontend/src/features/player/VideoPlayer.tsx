import {
  useCallback,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import {
  Loader2,
  Lock,
  Maximize,
  Minimize,
  Pause,
  Play,
  RotateCcw,
  Volume2,
  VolumeX,
} from 'lucide-react'

import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { useFullscreen } from '@/lib/use-fullscreen'
import { cn } from '@/lib/utils'

import { formatTime, spokenTime } from './spans'

const RATES = [0.75, 1, 1.25, 1.5, 2]
/** Arrow keys move this far. */
const STEP_MS = 5_000
/** The player reports its position late; a seek this far past the furthest point is not one. */
const SEEK_TOLERANCE_MS = 1_000
/** Between two time updates of continuous play, at 1x; a longer gap is a jump. */
const MAX_TICK_MS = 1_500
const BLOCKED_NOTE_MS = 4_000
/** In full screen the controls go away after this long without moving the pointer or a key. */
const IDLE_MS = 3_000

/** What the page may do to the player: an in-video question pauses it and moves it. */
export type PlayerHandle = {
  pause: () => void
  play: () => void
  /** Goes there, as far as the learner may go; also while locked. */
  seek: (ms: number) => void
  /** Gives the keys back to the player, after what covered it is gone. */
  focus: () => void
  /** Where it is now, in milliseconds. */
  position: () => number
}

type Props = {
  ref?: React.Ref<PlayerHandle>
  src: string
  durationMs: number
  /** Where to start. */
  startMs: number
  /** The furthest point already watched; without canSeekAhead nobody seeks past it. */
  reachMs: number
  canSeekAhead: boolean
  /** A part just played, without skipping. */
  onPlayed: (fromMs: number, toMs: number) => void
  /** Paused, ended or moved: a moment to save. */
  onStop: (positionMs: number) => void
  /** Asks for a new address: it expires after a few hours. */
  onReload: () => Promise<unknown>
  /** Something covers the video (an in-video question): it stays paused, the play and seek
   *  controls and the keys do nothing. */
  locked?: boolean
  /** Called before moving ahead from fromMs to toMs: where to stop instead, or null. */
  stopBefore?: (fromMs: number, toMs: number) => number | null
  /** Drawn on the progress bar, which is the positioned box. */
  markers?: ReactNode
  /** Drawn over the video; told whether the player is in full screen. */
  overlay?: (fullscreen: boolean) => ReactNode
  /** Lines to show with the CC button, in time order; none hides the button. */
  captions?: Caption[]
}

export type Caption = { startMs: number; endMs: number; text: string }

const CAPTIONS_KEY = 'xl:captions'

/** The line being said at ms, by halving the list (it may hold thousands). */
function captionAt(captions: Caption[], ms: number): Caption | undefined {
  let low = 0
  let high = captions.length - 1
  let found: Caption | undefined
  while (low <= high) {
    const middle = (low + high) >> 1
    if (captions[middle].startMs <= ms) {
      found = captions[middle]
      low = middle + 1
    } else {
      high = middle - 1
    }
  }
  return found && ms < found.endMs ? found : undefined
}

/**
 * UC-05 steps 2–3 and 3a (Figma 318:18213, 325:15332): plays an MP4 with its own controls,
 * reports the parts really played and keeps the learner from skipping ahead of them.
 */
export function VideoPlayer({
  ref,
  src,
  durationMs,
  startMs,
  reachMs,
  canSeekAhead,
  onPlayed,
  onStop,
  onReload,
  locked = false,
  stopBefore,
  markers,
  overlay,
  captions = [],
}: Props) {
  // Remembered between videos: someone who needs them keeps them on.
  const [captionsOn, setCaptionsOn] = useState(() => localStorage.getItem(CAPTIONS_KEY) === 'on')
  const toggleCaptions = () =>
    setCaptionsOn((on) => {
      localStorage.setItem(CAPTIONS_KEY, on ? 'off' : 'on')
      return !on
    })
  const playerRef = useRef<HTMLDivElement>(null)
  // For the speed menu, which must open inside the player in full screen.
  const [player, setPlayer] = useState<HTMLDivElement | null>(null)
  const attachPlayer = useCallback((element: HTMLDivElement | null) => {
    playerRef.current = element
    setPlayer(element)
  }, [])
  const videoRef = useRef<HTMLVideoElement>(null)
  const fullscreen = useFullscreen(playerRef)
  const [playing, setPlaying] = useState(false)
  const [idle, setIdle] = useState(false)
  const [rateOpen, setRateOpen] = useState(false)
  const idleTimer = useRef<number>(undefined)
  const [waiting, setWaiting] = useState(false)
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [currentMs, setCurrentMs] = useState(startMs)
  const [rate, setRate] = useState(1)
  const [muted, setMuted] = useState(false)
  const [blockedAt, setBlockedAt] = useState<number | null>(null)
  const [reach, setReach] = useState(() => Math.max(reachMs, startMs))
  /** Position at the last time update of continuous play; null after a jump. */
  const last = useRef<number | null>(null)
  /** Where to be once the file has loaded: the start, or where it failed. */
  const resumeAt = useRef(startMs)
  /** Where the player was before the seek under way: where a seek comes from. */
  const shownAt = useRef(startMs)
  /** A seek asked for through the handle: it is not checked again. */
  const forced = useRef(false)

  useEffect(() => {
    if (blockedAt === null) return
    const timer = window.setTimeout(() => setBlockedAt(null), BLOCKED_NOTE_MS)
    return () => window.clearTimeout(timer)
  }, [blockedAt])

  const wake = () => {
    if (!fullscreen.active) return
    setIdle(false)
    window.clearTimeout(idleTimer.current)
    idleTimer.current = window.setTimeout(() => setIdle(true), IDLE_MS)
  }
  useEffect(() => {
    if (!fullscreen.active) return
    idleTimer.current = window.setTimeout(() => setIdle(true), IDLE_MS)
    return () => {
      window.clearTimeout(idleTimer.current)
      setIdle(false)
    }
  }, [fullscreen.active])
  // The pointer never leaves a player in full screen, so hovering cannot tell there.
  const controlsHidden = fullscreen.active && playing && idle && !rateOpen

  const now = () => (videoRef.current?.currentTime ?? 0) * 1000

  /** Where the learner may go; tells them when it is not where they asked. */
  function allowed(fromMs: number, targetMs: number) {
    let target = Math.min(Math.max(targetMs, 0), durationMs)
    if (!canSeekAhead && target > reach + SEEK_TOLERANCE_MS) {
      setBlockedAt(target)
      target = reach
    }
    return (target > fromMs ? stopBefore?.(fromMs, target) : null) ?? target
  }

  function seekTo(targetMs: number) {
    const video = videoRef.current
    if (!video || locked) return
    video.currentTime = allowed(shownAt.current, targetMs) / 1000
  }

  useImperativeHandle(
    ref,
    () => ({
      pause: () => videoRef.current?.pause(),
      play: () => void videoRef.current?.play().catch(() => {}),
      seek: (ms) => {
        const video = videoRef.current
        if (!video) return
        forced.current = true
        video.currentTime = Math.min(Math.max(ms, 0), canSeekAhead ? durationMs : reach) / 1000
      },
      focus: () => playerRef.current?.focus({ preventScroll: true }),
      position: () => (videoRef.current?.currentTime ?? 0) * 1000,
    }),
    [canSeekAhead, durationMs, reach],
  )

  useEffect(() => {
    if (locked) videoRef.current?.pause()
  }, [locked])

  function togglePlay() {
    const video = videoRef.current
    if (!video || locked) return
    // Refused when the browser wants a click first; the big button stays.
    if (video.paused || video.ended) void video.play().catch(() => {})
    else video.pause()
  }

  function onTimeUpdate() {
    const video = videoRef.current
    if (!video) return
    const t = now()
    setCurrentMs(t)
    if (!video.seeking) shownAt.current = t
    if (video.paused || video.seeking) return
    const from = last.current
    last.current = t
    if (from === null) return
    const step = t - from
    if (step <= 0 || step > MAX_TICK_MS * video.playbackRate) return
    setReach((r) => Math.max(r, t))
    onPlayed(from, t)
  }

  function onSeeking() {
    last.current = null
    if (forced.current) return
    // Also seeks that did not come from these controls: media keys, the browser's menu.
    const t = now()
    const target = allowed(shownAt.current, t)
    if (target !== t && videoRef.current) videoRef.current.currentTime = target / 1000
  }

  function onSeeked() {
    forced.current = false
    const t = now()
    shownAt.current = t
    setCurrentMs(t)
    last.current = videoRef.current?.paused ? null : t
    onStop(t)
  }

  const onKeyDown = (event: React.KeyboardEvent) => {
    wake()
    if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey) return
    if (locked && event.key !== 'f' && event.key !== 'm') return
    const onControl =
      event.target instanceof Element && event.target.closest('button, [role=slider]')
    if ((event.key === ' ' && !onControl) || event.key === 'k') togglePlay()
    else if (event.key === 'ArrowLeft' && !onControl) seekTo(now() - STEP_MS)
    else if (event.key === 'ArrowRight' && !onControl) seekTo(now() + STEP_MS)
    else if (event.key === 'm') setMuted((m) => !m)
    else if (event.key === 'f' && fullscreen.supported) fullscreen.toggle()
    else return
    event.preventDefault()
  }

  useEffect(() => {
    if (videoRef.current) videoRef.current.playbackRate = rate
  }, [rate, attempt])

  return (
    <div
      ref={attachPlayer}
      role="group"
      aria-label="Trình phát video"
      tabIndex={0}
      onKeyDown={onKeyDown}
      onPointerDown={wake}
      onPointerMove={wake}
      data-playing={playing || undefined}
      className={cn(
        // isolate: what is drawn over the video stays under the page header when scrolled.
        // Not below 768 px, where an in-video question is a sheet over the whole page.
        'group/player relative overflow-hidden bg-foreground text-white md:isolate outline-none focus-visible:ring-3 focus-visible:ring-ring/50',
        fullscreen.active ? 'flex h-full items-center' : 'aspect-video rounded-[10px]',
        controlsHidden && 'cursor-none',
      )}
    >
      <video
        key={attempt}
        ref={videoRef}
        src={src}
        preload="metadata"
        playsInline
        muted={muted}
        onClick={togglePlay}
        onLoadedMetadata={() => {
          const video = videoRef.current
          if (video && resumeAt.current > 0) video.currentTime = resumeAt.current / 1000
        }}
        onPlay={() => {
          if (locked) videoRef.current?.pause()
          else setPlaying(true)
        }}
        onPlaying={() => {
          setWaiting(false)
          last.current = now()
        }}
        onPause={() => {
          setPlaying(false)
          last.current = null
          onStop(now())
        }}
        onEnded={() => {
          setPlaying(false)
          last.current = null
          onStop(durationMs)
        }}
        onWaiting={() => setWaiting(true)}
        onCanPlay={() => setWaiting(false)}
        onTimeUpdate={onTimeUpdate}
        onSeeking={onSeeking}
        onSeeked={onSeeked}
        onError={() => {
          resumeAt.current = now() || resumeAt.current
          setFailed(true)
        }}
        className="size-full object-contain"
      />

      {failed ? (
        <div
          role="alert"
          className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-foreground px-6 text-center text-sm"
        >
          <p>Không phát được video. Kiểm tra kết nối mạng rồi thử lại.</p>
          <Button
            size="s"
            onClick={() => {
              setFailed(false)
              // A new address only helps when the old one expired; the same one is tried again.
              void onReload().finally(() => setAttempt((n) => n + 1))
            }}
          >
            <RotateCcw />
            Thử lại
          </Button>
        </div>
      ) : !playing ? (
        <button
          type="button"
          aria-label="Phát video"
          onClick={togglePlay}
          className="absolute top-1/2 left-1/2 flex size-[72px] -translate-1/2 items-center justify-center rounded-full bg-white text-foreground shadow-lg outline-none focus-visible:ring-3 focus-visible:ring-white/60"
        >
          <Play aria-hidden className="size-7 translate-x-0.5 fill-current" />
        </button>
      ) : waiting ? (
        <Loader2
          aria-label="Đang tải"
          className="absolute top-1/2 left-1/2 size-10 -translate-1/2 animate-spin text-white/80"
        />
      ) : null}

      {blockedAt !== null ? (
        <div
          role="status"
          className="absolute bottom-[86px] left-1/2 flex max-w-[calc(100%-32px)] -translate-x-1/2 items-center gap-2.5 rounded-xl bg-white py-3 pr-[18px] pl-4 text-foreground shadow-[0_8px_24px_rgb(0_0_0/25%)]"
        >
          <Lock aria-hidden className="size-[18px] shrink-0 text-primary" />
          <div className="flex min-w-0 flex-col gap-0.5">
            <p className="text-sm font-semibold">Bạn cần xem hết phần trước</p>
            <p className="text-xs text-muted-foreground">
              Bạn mới xem đến {formatTime(reach)}. Có thể tua lùi để xem lại bất kỳ lúc
              nào.
            </p>
          </div>
        </div>
      ) : null}

      {captionsOn && captions.length ? <CaptionLine caption={captionAt(captions, currentMs)} /> : null}

      {overlay?.(fullscreen.active)}

      {/* Out of sight while playing until the pointer or Tab gets there. Touch screens cannot
          hover, so there the controls stay. In full screen, on any device: after a while. */}
      <div
        // A clicked button would keep the focus, and Space would press it again.
        onMouseDown={(event) => event.preventDefault()}
        className={cn(
          'absolute inset-x-0 bottom-0 flex items-center gap-3.5 bg-linear-to-t from-black/60 to-transparent px-5 pt-8 pb-4 motion-safe:transition-opacity',
          fullscreen.active
            ? controlsHidden && 'pointer-events-none opacity-0'
            : '[@media(hover:hover)]:group-data-playing/player:not-group-hover/player:not-has-focus-visible:opacity-0',
        )}
      >
        <ControlButton
          label={playing ? 'Tạm dừng' : 'Phát'}
          onClick={togglePlay}
          disabled={locked}
          className="border-transparent px-1"
        >
          {playing ? <Pause className="size-[18px]" /> : <Play className="size-[18px]" />}
        </ControlButton>
        <TimeLabel ms={currentMs} longest={durationMs} />
        <SeekBar
          currentMs={currentMs}
          durationMs={durationMs}
          reachMs={canSeekAhead ? durationMs : reach}
          blockedAt={blockedAt}
          disabled={locked}
          onSeek={seekTo}
        >
          {markers}
        </SeekBar>
        <TimeLabel ms={durationMs} longest={durationMs} />
        {captions.length ? (
          <ControlButton
            label={captionsOn ? 'Tắt phụ đề' : 'Bật phụ đề'}
            aria-pressed={captionsOn}
            onClick={toggleCaptions}
            className="font-semibold aria-pressed:border-white aria-pressed:bg-white aria-pressed:text-foreground"
          >
            CC
          </ControlButton>
        ) : null}
        <DropdownMenu open={rateOpen} onOpenChange={setRateOpen}>
          <DropdownMenuTrigger asChild>
            <ControlButton label={`Tốc độ phát ${rate}x`}>{rate}x</ControlButton>
          </DropdownMenuTrigger>
          <DropdownMenuContent
            align="end"
            container={fullscreen.active ? player : undefined}
            onCloseAutoFocus={(event) => event.preventDefault()}
          >
            <DropdownMenuRadioGroup value={String(rate)} onValueChange={(v) => setRate(Number(v))}>
              {RATES.map((r) => (
                <DropdownMenuRadioItem key={r} value={String(r)}>
                  {r === 1 ? 'Bình thường' : `${r}x`}
                </DropdownMenuRadioItem>
              ))}
            </DropdownMenuRadioGroup>
          </DropdownMenuContent>
        </DropdownMenu>
        <ControlButton
          label={muted ? 'Bật tiếng' : 'Tắt tiếng'}
          onClick={() => setMuted((m) => !m)}
          className="border-transparent px-1 max-sm:hidden"
        >
          {muted ? <VolumeX className="size-[18px]" /> : <Volume2 className="size-[18px]" />}
        </ControlButton>
        {fullscreen.supported ? (
          <ControlButton
            label={fullscreen.active ? 'Thoát toàn màn hình' : 'Toàn màn hình'}
            onClick={fullscreen.toggle}
            className="border-transparent px-1"
          >
            {fullscreen.active ? (
              <Minimize className="size-[18px]" />
            ) : (
              <Maximize className="size-[18px]" />
            )}
          </ControlButton>
        ) : null}
      </div>
    </div>
  )
}

/**
 * A time on the control bar, as wide as the longest one: Be Vietnam Pro has no tabular
 * figures, so "00:41" and "00:42" differ by a pixel or two and the bar would move.
 */
function TimeLabel({ ms, longest }: { ms: number; longest: number }) {
  return (
    <span
      className="shrink-0 text-center text-[13px] leading-[19.5px] tabular-nums"
      style={{ width: `calc(${formatTime(longest).length}ch + 2px)` }}
    >
      {formatTime(ms)}
    </span>
  )
}

function CaptionLine({ caption }: { caption?: Caption }) {
  return (
    <div
      aria-live="off"
      className="pointer-events-none absolute inset-x-4 bottom-[76px] flex justify-center"
    >
      {caption ? (
        <p className="max-w-[min(90%,720px)] rounded-md bg-black/75 px-3 py-1.5 text-center text-[15px] leading-[22px] whitespace-pre-line sm:text-lg sm:leading-7">
          {caption.text}
        </p>
      ) : null}
    </div>
  )
}

function ControlButton({
  label,
  className,
  ...props
}: React.ComponentProps<'button'> & { label: string }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      className={cn(
        'flex h-8 min-w-8 shrink-0 items-center justify-center rounded-md border border-text-secondary px-2 text-[13px] leading-[19.5px] outline-none hover:bg-white/10 focus-visible:ring-3 focus-visible:ring-white/60 disabled:opacity-50 disabled:hover:bg-transparent',
        className,
      )}
      {...props}
    />
  )
}

/** The progress bar. The part past reachMs cannot be reached yet: it stays darker. */
function SeekBar({
  currentMs,
  durationMs,
  reachMs,
  blockedAt,
  disabled,
  onSeek,
  children,
}: {
  currentMs: number
  durationMs: number
  reachMs: number
  blockedAt: number | null
  disabled: boolean
  onSeek: (ms: number) => void
  children?: ReactNode
}) {
  const trackRef = useRef<HTMLDivElement>(null)
  const [dragMs, setDragMs] = useState<number | null>(null)
  const shownMs = dragMs ?? currentMs
  const pct = (ms: number) => `${(Math.min(Math.max(ms / durationMs, 0), 1) * 100).toFixed(3)}%`

  const msAt = (clientX: number) => {
    const rect = trackRef.current?.getBoundingClientRect()
    if (!rect || rect.width === 0) return 0
    return (Math.min(Math.max(clientX - rect.left, 0), rect.width) / rect.width) * durationMs
  }

  return (
    <div
      ref={trackRef}
      role="slider"
      tabIndex={0}
      aria-label="Vị trí phát"
      aria-valuemin={0}
      aria-valuemax={Math.round(durationMs / 1000)}
      aria-valuenow={Math.round(shownMs / 1000)}
      aria-valuetext={`${spokenTime(shownMs)} trên ${spokenTime(durationMs)}`}
      aria-disabled={disabled || undefined}
      onKeyDown={(event) => {
        if (disabled) return
        const to = {
          ArrowLeft: currentMs - STEP_MS,
          ArrowDown: currentMs - STEP_MS,
          ArrowRight: currentMs + STEP_MS,
          ArrowUp: currentMs + STEP_MS,
          Home: 0,
          End: durationMs,
        }[event.key]
        if (to === undefined) return
        event.preventDefault()
        onSeek(to)
      }}
      onPointerDown={(event) => {
        if (event.button !== 0 || disabled) return
        event.currentTarget.setPointerCapture(event.pointerId)
        setDragMs(msAt(event.clientX))
      }}
      onPointerMove={(event) => {
        if (dragMs !== null) setDragMs(msAt(event.clientX))
      }}
      onPointerUp={(event) => {
        if (dragMs === null) return
        onSeek(msAt(event.clientX))
        setDragMs(null)
      }}
      onPointerCancel={() => setDragMs(null)}
      className="group/seek relative flex h-6 min-w-0 flex-1 cursor-pointer touch-none aria-disabled:cursor-default items-center rounded-full outline-none focus-visible:ring-3 focus-visible:ring-white/60"
    >
      <div className="relative h-1 w-full overflow-hidden rounded-full bg-[#3a404d]">
        <div className="absolute inset-y-0 left-0 bg-white/30" style={{ width: pct(reachMs) }} />
        <div className="absolute inset-y-0 left-0 bg-white" style={{ width: pct(shownMs) }} />
      </div>
      {children}
      <div
        aria-hidden
        className="absolute size-3 -translate-x-1/2 rounded-full bg-white opacity-0 shadow group-hover/seek:opacity-100 group-focus-visible/seek:opacity-100"
        style={{ left: pct(shownMs) }}
      />
      {blockedAt !== null ? (
        <div
          aria-hidden
          className="absolute h-3.5 w-0.5 -translate-x-1/2 bg-[#b2b0ab]"
          style={{ left: pct(blockedAt) }}
        />
      ) : null}
    </div>
  )
}
