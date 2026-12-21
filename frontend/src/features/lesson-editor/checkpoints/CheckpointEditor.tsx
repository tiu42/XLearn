import { useId, useRef, useState } from 'react'
import { CircleAlert } from 'lucide-react'

import { Pill } from '@/components/app/course/Pill'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { CheckpointTrack } from '@/features/checkpoints/CheckpointTrack'
import { formatTime } from '@/features/player/spans'
import { VideoPlayer, type PlayerHandle } from '@/features/player/VideoPlayer'
import { cn } from '@/lib/utils'

import type { AuthoringLesson } from '../api'
import { useMedia, type MediaAsset } from '../video/api'
import {
  inOrder,
  MAX_CHECKPOINTS,
  parseTime,
  timeProblem,
  timeProblems,
  TYPE_LABEL,
  videoLength,
  type Checkpoint,
  type TimeProblem,
} from './draft'

/** The question panel: at which checkpoint, or where a new one goes. */
export type Asking = { checkpoint: Checkpoint | null; atMs: number }

export const ADD_BUTTON_ID = 'add-checkpoint'

function problemText(atMs: number, problem: TimeProblem): string {
  return problem.kind === 'outside'
    ? `Mốc ${formatTime(atMs)} nằm ngoài độ dài video. Chọn thời điểm khác.`
    : `Mốc ${formatTime(atMs)} cách mốc ${formatTime(problem.toMs)} chưa đến 10 giây. Chọn thời điểm khác.`
}

/** "Câu hỏi giữa video" (UC-16 2b; Figma 336:14968). Changes the list only; the page saves it. */
export function CheckpointEditor({
  lesson,
  items,
  onChange,
  asking,
  onAsk,
}: {
  lesson: AuthoringLesson
  items: Checkpoint[]
  onChange: (items: Checkpoint[]) => void
  /** While a question is being chosen, the list stays as it is. */
  asking: Asking | null
  onAsk: (asking: Asking) => void
}) {
  const uid = useId()
  const player = useRef<PlayerHandle>(null)
  const durationMs = videoLength(lesson)
  const problems = timeProblems(items, durationMs)
  const [typed, setTyped] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [moving, setMoving] = useState<string | null>(null)
  const [removed, setRemoved] = useState<Checkpoint | null>(null)
  const busy = asking !== null
  const full = items.length >= MAX_CHECKPOINTS
  const playedMs = () => Math.floor((player.current?.position() ?? 0) / 1000) * 1000

  function add(atMs: number | null) {
    if (atMs === null) return setError('Nhập mốc dạng phút:giây, ví dụ 05:46.')
    const problem = timeProblem(atMs, items, durationMs)
    if (problem) return setError(problemText(atMs, problem))
    player.current?.pause()
    player.current?.seek(atMs)
    setError(null)
    setTyped('')
    setMoving(null)
    setRemoved(null)
    onAsk({ checkpoint: null, atMs })
  }

  return (
    <div className="flex flex-col gap-4">
      {lesson.video && durationMs !== null ? (
        <>
          <Player
            key={lesson.video.id}
            ref={player}
            asset={lesson.video}
            durationMs={durationMs}
            items={items}
            activeId={asking?.checkpoint?.id}
          />
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <label htmlFor={`${uid}-at`} className="text-[13px] text-muted-foreground">
                Hoặc nhập mốc
              </label>
              <Input
                id={`${uid}-at`}
                className="h-10 w-24"
                placeholder="mm:ss"
                value={typed}
                disabled={busy || full}
                aria-invalid={error !== null}
                aria-describedby={error ? `${uid}-error` : undefined}
                onChange={(event) => {
                  setTyped(event.target.value)
                  setError(null)
                }}
                onKeyDown={(event) => {
                  if (event.key !== 'Enter') return
                  event.preventDefault() // the page is a form
                  add(parseTime(typed))
                }}
              />
              <Button
                type="button"
                variant="outline"
                size="s"
                className="border-input bg-surface"
                disabled={busy || full}
                onClick={() => add(parseTime(typed))}
              >
                Thêm tại mốc
              </Button>
            </div>
            <Button
              id={ADD_BUTTON_ID}
              type="button"
              size="s"
              disabled={busy || full}
              onClick={() => add(playedMs())}
            >
              Thêm câu hỏi tại đây
            </Button>
          </div>
          {error ? (
            <p
              id={`${uid}-error`}
              role="alert"
              className="text-[13px] leading-5 text-destructive"
            >
              {error}
            </p>
          ) : null}
          {full ? (
            <p className="text-[13px] leading-5 text-muted-foreground">
              Mỗi video có tối đa {MAX_CHECKPOINTS} mốc câu hỏi.
            </p>
          ) : null}
        </>
      ) : (
        <Alert variant="warning">
          <CircleAlert />
          <AlertDescription className="text-[13px] leading-5">
            {lesson.video?.status === 'PROCESSING'
              ? 'Video đang được xử lý. Đặt được câu hỏi khi video đã xử lý xong.'
              : 'Bài chưa có video xem được. Tải video lên ở tab Video trước khi đặt câu hỏi.'}
          </AlertDescription>
        </Alert>
      )}
      <div className="flex flex-col gap-2">
        <h2 className="text-sm leading-[21px] font-semibold">{items.length} mốc câu hỏi</h2>
        <p role="status" className="text-[13px] leading-5 text-muted-foreground empty:hidden">
          {removed ? (
            <>
              Đã xóa mốc {formatTime(removed.atMs)}.{' '}
              <button
                type="button"
                className="rounded font-medium text-primary outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50"
                disabled={busy}
                onClick={() => {
                  onChange(inOrder([...items, removed]))
                  setRemoved(null)
                }}
              >
                Hoàn tác
              </button>
            </>
          ) : null}
        </p>
        {items.length === 0 ? (
          <p className="text-[13px] leading-5 text-muted-foreground">
            Phát video tới chỗ muốn hỏi rồi bấm “Thêm câu hỏi tại đây”. Mọi người học gặp cùng câu ở
            cùng mốc; câu hỏi không tính điểm.
          </p>
        ) : (
          <ul className="flex flex-col gap-2">
            {items.map((item) => (
              <Row
                key={item.id}
                item={item}
                active={asking?.checkpoint?.id === item.id}
                disabled={busy}
                problem={problems.get(item.id)}
                moving={moving === item.id}
                onSeek={() => player.current?.seek(item.atMs)}
                onEdit={() => {
                  setMoving(null)
                  setRemoved(null)
                  setError(null)
                  player.current?.pause()
                  player.current?.seek(item.atMs)
                  onAsk({ checkpoint: item, atMs: item.atMs })
                }}
                onMoving={(open) => setMoving(open ? item.id : null)}
                onMove={(atMs) => {
                  const others = items.filter((other) => other.id !== item.id)
                  const problem = timeProblem(atMs, others, durationMs)
                  if (problem) return problemText(atMs, problem)
                  onChange(inOrder([...others, { ...item, atMs }]))
                  setMoving(null)
                  return null
                }}
                playedMs={durationMs === null ? null : playedMs}
                onRemove={() => {
                  onChange(items.filter((other) => other.id !== item.id))
                  setMoving(null)
                  setRemoved(item)
                }}
              />
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}

function Player({
  ref,
  asset: initial,
  durationMs,
  items,
  activeId,
}: {
  ref: React.Ref<PlayerHandle>
  asset: MediaAsset
  durationMs: number
  items: Checkpoint[]
  activeId: string | undefined
}) {
  const { data: asset, refetch } = useMedia(initial)
  return (
    <VideoPlayer
      ref={ref}
      src={asset.url ?? ''}
      durationMs={durationMs}
      startMs={0}
      reachMs={durationMs}
      canSeekAhead
      onPlayed={() => {}}
      onStop={() => {}}
      onReload={() => refetch()}
      markers={
        <CheckpointTrack
          markers={items.map(({ id, atMs, allowSkip }) => ({
            id,
            atMs,
            allowSkip,
            state: 'PENDING',
          }))}
          durationMs={durationMs}
          activeId={activeId}
        />
      }
    />
  )
}

const ACTION =
  'rounded px-1 text-[13px] leading-5 font-medium text-primary outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50 disabled:hover:no-underline'

function Row({
  item,
  active,
  disabled,
  problem,
  moving,
  onSeek,
  onEdit,
  onMoving,
  onMove,
  playedMs,
  onRemove,
}: {
  item: Checkpoint
  active: boolean
  disabled: boolean
  problem: TimeProblem | undefined
  moving: boolean
  onSeek: () => void
  onEdit: () => void
  onMoving: (open: boolean) => void
  /** Why it cannot go there, or null once moved. */
  onMove: (atMs: number) => string | null
  /** Where the player is; null without a video. */
  playedMs: (() => number) | null
  onRemove: () => void
}) {
  const time = formatTime(item.atMs)
  return (
    <li
      aria-current={active || undefined}
      className={cn(
        'flex flex-col gap-2 rounded-xl border px-3.5 py-3',
        active && 'border-primary bg-primary/5',
        problem && 'border-warning',
      )}
    >
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          title="Tua video tới mốc này"
          className="rounded-full outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
          onClick={onSeek}
        >
          <Pill>{time}</Pill>
        </button>
        <Pill>{TYPE_LABEL[item.question.type]}</Pill>
        {item.allowSkip ? null : <Pill>Bắt buộc trả lời</Pill>}
        {item.isUsable ? null : <Pill tone="warning">Đã ngưng dùng</Pill>}
        <div className="ml-auto flex items-center gap-1">
          <button
            type="button"
            className={ACTION}
            aria-label={`Sửa mốc ${time}`}
            disabled={disabled}
            onClick={onEdit}
          >
            Sửa
          </button>
          <button
            type="button"
            className={ACTION}
            aria-label={`Dời mốc ${time}`}
            aria-expanded={moving}
            disabled={disabled}
            onClick={() => onMoving(!moving)}
          >
            Dời
          </button>
          <button
            type="button"
            className={ACTION}
            aria-label={`Xóa mốc ${time}`}
            disabled={disabled}
            onClick={onRemove}
          >
            Xóa
          </button>
        </div>
      </div>
      <p className="text-[13px] leading-5 whitespace-pre-line wrap-anywhere">
        {item.question.stem}
      </p>
      {item.isUsable ? null : (
        <p className="text-[13px] leading-5 text-warning">
          Người học không gặp mốc này vì câu hỏi đã ngưng dùng. Bấm Sửa để chọn câu khác.
        </p>
      )}
      {problem ? (
        <p className="text-[13px] leading-5 text-warning">{problemText(item.atMs, problem)}</p>
      ) : null}
      {moving && !disabled ? (
        <Move from={item.atMs} playedMs={playedMs} onMove={onMove} onClose={() => onMoving(false)} />
      ) : null}
    </li>
  )
}

function Move({
  from,
  playedMs,
  onMove,
  onClose,
}: {
  from: number
  playedMs: (() => number) | null
  onMove: (atMs: number) => string | null
  onClose: () => void
}) {
  const uid = useId()
  const [typed, setTyped] = useState(() => formatTime(from))
  const [error, setError] = useState<string | null>(null)
  function move() {
    const atMs = parseTime(typed)
    setError(atMs === null ? 'Nhập mốc dạng phút:giây, ví dụ 05:46.' : onMove(atMs))
  }
  return (
    <div className="flex flex-col gap-2 border-t pt-3">
      <div className="flex flex-wrap items-center gap-2">
        <label htmlFor={`${uid}-to`} className="text-[13px] text-muted-foreground">
          Dời tới
        </label>
        <Input
          id={`${uid}-to`}
          autoFocus
          className="h-10 w-24"
          value={typed}
          aria-invalid={error !== null}
          aria-describedby={error ? `${uid}-error` : undefined}
          onChange={(event) => {
            setTyped(event.target.value)
            setError(null)
          }}
          onKeyDown={(event) => {
            if (event.key === 'Escape') return onClose()
            if (event.key !== 'Enter') return
            event.preventDefault()
            move()
          }}
        />
        {playedMs ? (
          <Button
            type="button"
            variant="ghost"
            size="s"
            onClick={() => {
              setTyped(formatTime(playedMs()))
              setError(null)
            }}
          >
            Lấy vị trí đang phát
          </Button>
        ) : null}
        <Button
          type="button"
          variant="outline"
          size="s"
          className="ml-auto border-input bg-surface"
          onClick={move}
        >
          Dời mốc
        </Button>
      </div>
      {error ? (
        <p id={`${uid}-error`} role="alert" className="text-[13px] leading-5 text-destructive">
          {error}
        </p>
      ) : null}
    </div>
  )
}
