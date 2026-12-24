import { useId, useRef, useState } from 'react'
import { CircleAlert, Plus } from 'lucide-react'

import { Pill } from '@/components/app/course/Pill'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { CheckpointTrack } from '@/features/checkpoints/CheckpointTrack'
import { formatTime } from '@/features/player/spans'
import { VideoPlayer, type PlayerHandle } from '@/features/player/VideoPlayer'
import { AddChoice } from '@/features/question-bank/AddChoice'
import { cn } from '@/lib/utils'

import type { AuthoringLesson } from '../api'
import { useMedia, type MediaAsset } from '../video/api'
import { PickCheckpointDialog, WriteCheckpointDialog } from './CheckpointDialogs'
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

/** The dialog open: for which checkpoint, or where a new one goes. */
type Asking = { from: 'write' | 'bank'; checkpoint: Checkpoint | null; atMs: number }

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
}: {
  lesson: AuthoringLesson
  items: Checkpoint[]
  onChange: (items: Checkpoint[]) => void
}) {
  const uid = useId()
  const player = useRef<PlayerHandle>(null)
  const durationMs = videoLength(lesson)
  const problems = timeProblems(items, durationMs)
  const [typed, setTyped] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [moving, setMoving] = useState<string | null>(null)
  const [removed, setRemoved] = useState<Checkpoint | null>(null)
  const [asking, setAsking] = useState<Asking | null>(null)
  /** The menu open, of which button, and where its question goes. */
  const [adding, setAdding] = useState<{ at: 'played' | 'typed'; atMs: number } | null>(null)
  const full = items.length >= MAX_CHECKPOINTS
  const playedMs = () => Math.floor((player.current?.position() ?? 0) / 1000) * 1000

  /** Opens the menu of ways to add a question, unless none can be there. */
  function add(at: 'played' | 'typed') {
    const atMs = at === 'played' ? playedMs() : parseTime(typed)
    if (atMs === null) return setError('Nhập mốc dạng phút:giây, ví dụ 05:46.')
    const problem = timeProblem(atMs, items, durationMs)
    if (problem) return setError(problemText(atMs, problem))
    player.current?.pause()
    player.current?.seek(atMs)
    setError(null)
    setMoving(null)
    setRemoved(null)
    setAdding({ at, atMs })
  }

  function change(item: Checkpoint, from: Asking['from']) {
    setMoving(null)
    setRemoved(null)
    setError(null)
    player.current?.pause()
    player.current?.seek(item.atMs)
    setAsking({ from, checkpoint: item, atMs: item.atMs })
  }

  const dialog = asking && {
    checkpoint: asking.checkpoint,
    atMs: asking.atMs,
    onAttach: (attached: Checkpoint) => {
      onChange(inOrder([...items.filter((item) => item.id !== attached.id), attached]))
      if (!asking.checkpoint) setTyped('')
      setAsking(null)
    },
    onClose: () => setAsking(null),
  }

  const addMenu = (at: 'played' | 'typed', trigger: React.ReactElement) => (
    <DropdownMenu
      open={adding?.at === at}
      onOpenChange={(open) => (open ? add(at) : setAdding(null))}
    >
      <DropdownMenuTrigger asChild>{trigger}</DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-72">
        {(
          [
            ['write', 'Câu mới', 'Soạn câu cho mốc này'],
            ['bank', 'Từ ngân hàng', 'Chọn câu Đã duyệt của khóa'],
          ] as const
        ).map(([from, title, description]) => (
          <AddChoice
            key={from}
            title={title}
            description={description}
            onSelect={() =>
              adding && setAsking({ from, checkpoint: null, atMs: adding.atMs })
            }
          />
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )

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
          />
          <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
            {addMenu(
              'played',
              <Button type="button" size="s" disabled={full}>
                <Plus aria-hidden />
                Thêm câu hỏi tại đây
              </Button>,
            )}
            <div className="flex flex-wrap items-center gap-2">
              <label htmlFor={`${uid}-at`} className="text-[13px] text-muted-foreground">
                Hoặc nhập mốc
              </label>
              <Input
                id={`${uid}-at`}
                className="h-10 w-24"
                placeholder="mm:ss"
                value={typed}
                disabled={full}
                aria-invalid={error !== null}
                aria-describedby={error ? `${uid}-error` : undefined}
                onChange={(event) => {
                  setTyped(event.target.value)
                  setError(null)
                }}
                onKeyDown={(event) => {
                  if (event.key !== 'Enter') return
                  event.preventDefault() // the page is a form
                  add('typed')
                }}
              />
              {addMenu(
                'typed',
                <Button
                  type="button"
                  variant="outline"
                  size="s"
                  className="border-input bg-surface"
                  disabled={full}
                >
                  Thêm tại mốc
                </Button>,
              )}
            </div>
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
        <Alert variant="warning" dismissible>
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
                className="rounded font-medium text-primary outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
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
                problem={problems.get(item.id)}
                moving={moving === item.id}
                onSeek={() => player.current?.seek(item.atMs)}
                onEdit={() => change(item, 'write')}
                onSwap={() => change(item, 'bank')}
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
      {dialog && asking.from === 'write' ? (
        <WriteCheckpointDialog {...dialog} />
      ) : dialog ? (
        <PickCheckpointDialog
          {...dialog}
          courseId={lesson.courseId}
          takenIds={items
            // Its own question can be chosen again only to drop what was changed in it here.
            .filter((item) => item.id !== asking.checkpoint?.id || !item.isEdited)
            .flatMap((item) => item.questionId ?? [])}
        />
      ) : null}
    </div>
  )
}

function Player({
  ref,
  asset: initial,
  durationMs,
  items,
}: {
  ref: React.Ref<PlayerHandle>
  asset: MediaAsset
  durationMs: number
  items: Checkpoint[]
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
        />
      }
    />
  )
}

const ACTION =
  'rounded px-1 text-[13px] leading-5 font-medium text-primary outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50 disabled:hover:no-underline'

function Row({
  item,
  problem,
  moving,
  onSeek,
  onEdit,
  onSwap,
  onMoving,
  onMove,
  playedMs,
  onRemove,
}: {
  item: Checkpoint
  problem: TimeProblem | undefined
  moving: boolean
  onSeek: () => void
  onEdit: () => void
  /** Another question of the bank in its place. */
  onSwap: () => void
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
      className={cn(
        'flex flex-col gap-2 rounded-xl border px-3.5 py-3',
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
            onClick={onEdit}
          >
            Sửa
          </button>
          <button
            type="button"
            className={ACTION}
            aria-label={`Đổi câu ở mốc ${time}`}
            onClick={onSwap}
          >
            Đổi câu
          </button>
          <button
            type="button"
            className={ACTION}
            aria-label={`Dời mốc ${time}`}
            aria-expanded={moving}
            onClick={() => onMoving(!moving)}
          >
            Dời
          </button>
          <button
            type="button"
            className={ACTION}
            aria-label={`Xóa mốc ${time}`}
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
          Người học không gặp mốc này vì câu hỏi đã ngưng dùng. Bấm Đổi câu để chọn câu khác.
        </p>
      )}
      {problem ? (
        <p className="text-[13px] leading-5 text-warning">{problemText(item.atMs, problem)}</p>
      ) : null}
      {moving ? (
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
