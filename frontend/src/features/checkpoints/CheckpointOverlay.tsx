import { useEffect, useId, useRef, useState } from 'react'
import {
  ArrowRight,
  CircleCheck,
  CircleX,
  ClipboardCheck,
  Clock,
  Loader2,
  RotateCcw,
} from 'lucide-react'

import { Button } from '@/components/ui/button'
import { formatTime } from '@/features/player/spans'
import { answerHint, type Answer } from '@/features/question/answer'
import { Explanation, OptionsResult } from '@/features/question/OptionsResult'
import { QuestionRenderer } from '@/features/question/QuestionRenderer'
import { errorMessage } from '@/lib/problem'
import { cn } from '@/lib/utils'

import { isGone, type Asking } from './useCheckpoints'

const NOTE_MS = 3_000
const FOCUSABLE = 'button, input, [href], [tabindex]:not([tabindex="-1"])'

type Props = {
  asking: Asking
  /** In full screen the question stays in the frame; otherwise small screens get a sheet. */
  fullscreen: boolean
  onChoose: (answer: Answer | null) => void
  onSubmit: () => void
  /** False when the checkpoint may not be skipped. */
  onSkip: () => boolean
  onRetry: () => void
  onProceed: () => void
  onRewatch: () => void
}

/**
 * The question at a checkpoint, over the paused video (UC-05 steps 4–6; 5.4; Figma 325:14400,
 * 325:14583, 325:14776, 325:14959, 325:15146). No countdown, no difficulty (NFR-A11Y-07).
 * Keys: the focus stays inside; 1–8 pick an option, Enter sends, Esc skips (NFR-A11Y-02).
 * Below 768 px, outside full screen, it is a sheet over the lower part of the screen.
 */
export function CheckpointOverlay({
  asking,
  fullscreen,
  onChoose,
  onSubmit,
  onSkip,
  onRetry,
  onProceed,
  onRewatch,
}: Props) {
  const { marker, stage } = asking
  const cardRef = useRef<HTMLDivElement>(null)
  const stemId = useId()
  const [note, setNote] = useState<string | null>(null)

  useEffect(() => {
    if (!note) return
    const timer = window.setTimeout(() => setNote(null), NOTE_MS)
    return () => window.clearTimeout(timer)
  }, [note])

  // Where the focus goes as the question moves on: the first option, then "Tiếp tục xem".
  useEffect(() => {
    const card = cardRef.current
    if (!card) return
    const target =
      stage.kind === 'asking'
        ? card.querySelector<HTMLElement>('input')
        : stage.kind === 'result'
          ? card.querySelector<HTMLElement>('[data-proceed]')
          : stage.kind === 'failed'
            ? card.querySelector<HTMLElement>('[data-retry]')
            : null
    ;(target ?? card).focus({ preventScroll: true })
  }, [stage.kind])

  function skip() {
    if (!onSkip()) setNote('Câu hỏi này không thể bỏ qua. Hãy chọn đáp án để xem tiếp.')
  }

  function onKeyDown(event: React.KeyboardEvent) {
    // The player's own keys (Space, arrows) must not act behind the question.
    event.stopPropagation()
    if (event.altKey || event.ctrlKey || event.metaKey) return
    if (event.key === 'Tab') return trapFocus(event, cardRef.current)
    if (event.key === 'Escape') {
      event.preventDefault()
      if (stage.kind === 'result') onProceed()
      else skip()
      return
    }
    if (stage.kind !== 'asking' || stage.sending) return
    const options = stage.question.question.options ?? []
    const index = Number(event.key) - 1
    if (Number.isInteger(index) && index >= 0 && index < options.length) {
      event.preventDefault()
      const key = options[index].key
      const chosen = stage.answer?.selectedKeys ?? []
      const next =
        stage.question.question.type === 'MULTI'
          ? chosen.includes(key)
            ? chosen.filter((k) => k !== key)
            : [...chosen, key].sort()
          : [key]
      onChoose(next.length ? { selectedKeys: next } : null)
      return
    }
    const onButton = event.target instanceof HTMLButtonElement
    if (event.key === 'Enter' && !onButton) {
      event.preventDefault()
      onSubmit()
    }
  }

  const sheet = !fullscreen
  return (
    <div
      className={cn(
        'absolute inset-x-0 top-0 bottom-16 z-10 flex items-center justify-center bg-black/60 px-4 py-3 text-foreground',
        sheet && 'max-md:fixed max-md:inset-0 max-md:z-50 max-md:items-end max-md:p-0',
      )}
    >
      {/* The card clips, its inner part scrolls: a scroll bar on the card itself would square
          off its right corners. */}
      <div
        ref={cardRef}
        role="dialog"
        aria-modal="true"
        aria-label={stage.kind === 'asking' || stage.kind === 'result' ? undefined : 'Câu hỏi nhanh'}
        aria-labelledby={stage.kind === 'asking' || stage.kind === 'result' ? stemId : undefined}
        tabIndex={-1}
        onKeyDown={onKeyDown}
        className={cn(
          'flex max-h-full w-full max-w-[600px] flex-col overflow-hidden rounded-2xl bg-surface shadow-[0_16px_40px_rgb(0_0_0/30%)] outline-none',
          sheet && 'max-md:max-h-[75dvh] max-md:max-w-none max-md:rounded-b-none',
        )}
      >
        <div className="relative flex min-h-0 flex-col gap-4 overflow-y-auto overscroll-contain p-5 [scrollbar-width:thin] sm:p-6">
          <Header atMs={marker.atMs} />
          <Body
            asking={asking}
            stemId={stemId}
            onChoose={onChoose}
            onSubmit={onSubmit}
            onSkip={skip}
            onRetry={onRetry}
            onProceed={onProceed}
            onRewatch={onRewatch}
          />
          {note ? (
            <p
              role="status"
              className="sticky bottom-0 self-center rounded-lg bg-foreground px-3.5 py-2 text-[13px] leading-5 text-background shadow-lg"
            >
              {note}
            </p>
          ) : null}
        </div>
      </div>
    </div>
  )
}

function Header({ atMs }: { atMs: number }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <p className="flex items-center gap-1.5 text-[13px] leading-5 font-semibold text-primary">
        <ClipboardCheck aria-hidden className="size-4" />
        Câu hỏi nhanh
      </p>
      <p className="flex items-center gap-1.5 rounded-full bg-panel px-2.5 py-1 text-xs leading-4 text-muted-foreground">
        <Clock aria-hidden className="size-3.5" />
        Video tạm dừng tại {formatTime(atMs)}
      </p>
    </div>
  )
}

function Body({
  asking,
  stemId,
  onChoose,
  onSubmit,
  onSkip,
  onRetry,
  onProceed,
  onRewatch,
}: Omit<Props, 'fullscreen' | 'onSkip'> & { stemId: string; onSkip: () => void }) {
  const { marker, stage } = asking
  const skipButton = (
    <Button
      variant="ghost"
      size="s"
      // Not disabled: a click must still say why it does nothing.
      aria-disabled={!marker.allowSkip || undefined}
      className={cn(!marker.allowSkip && 'opacity-50 hover:bg-transparent')}
      onClick={onSkip}
    >
      Bỏ qua
    </Button>
  )

  if (stage.kind === 'loading') {
    return (
      <div role="status" className="flex items-center gap-2 py-6 text-sm text-muted-foreground">
        <Loader2 aria-hidden className="size-4 animate-spin" />
        Đang tải câu hỏi…
      </div>
    )
  }

  if (stage.kind === 'failed') {
    const gone = isGone(stage)
    return (
      <>
        <p role="alert" className="text-sm leading-[21px]">
          {gone ? 'Câu hỏi này không còn nữa. Bạn có thể xem tiếp video.' : errorMessage(stage.error)}
        </p>
        <div className="flex flex-wrap justify-end gap-2">
          {gone ? (
            <Button size="s" data-retry onClick={onProceed}>
              Xem tiếp
              <ArrowRight />
            </Button>
          ) : (
            <>
              {skipButton}
              <Button size="s" data-retry onClick={onRetry}>
                <RotateCcw />
                Thử lại
              </Button>
            </>
          )}
        </div>
      </>
    )
  }

  const { question } = stage.question
  const stem = (
    <div className="flex flex-col gap-1">
      <p
        id={stemId}
        className="text-lg leading-[27px] font-semibold whitespace-pre-line wrap-anywhere"
      >
        {question.stem}
      </p>
      {stage.kind === 'asking' ? (
        <p className="text-[13px] leading-5 text-muted-foreground">{answerHint(question.type)}</p>
      ) : null}
    </div>
  )

  if (stage.kind === 'asking') {
    return (
      <>
        {stem}
        <QuestionRenderer
          name={`moc-${marker.id}`}
          type={question.type}
          options={question.options ?? null}
          answer={stage.answer}
          onChange={onChoose}
          labelledBy={stemId}
        />
        {stage.sendFailed ? (
          <p role="alert" className="text-[13px] leading-5 text-primary">
            Chưa gửi được câu trả lời. Kiểm tra kết nối mạng rồi bấm Gửi lại.
          </p>
        ) : null}
        <div className="flex flex-wrap justify-end gap-2">
          {skipButton}
          <Button
            size="s"
            disabled={!stage.answer?.selectedKeys?.length || stage.sending}
            onClick={stage.sendFailed ? onRetry : onSubmit}
          >
            {stage.sending ? <Loader2 className="animate-spin" /> : null}
            {stage.sendFailed ? 'Gửi lại' : 'Gửi'}
          </Button>
        </div>
      </>
    )
  }

  const { feedback } = stage
  return (
    <>
      {stem}
      <p
        role="status"
        className={cn(
          'flex items-center gap-1.5 text-sm leading-[21px] font-semibold',
          feedback.skipped
            ? 'text-muted-foreground'
            : feedback.isCorrect
              ? 'text-success'
              : 'text-primary',
        )}
      >
        {feedback.skipped ? null : feedback.isCorrect ? (
          <CircleCheck aria-hidden className="size-[18px]" />
        ) : (
          <CircleX aria-hidden className="size-[18px]" />
        )}
        {feedback.skipped
          ? 'Bạn đã bỏ qua câu này'
          : feedback.isCorrect
            ? 'Chính xác'
            : 'Chưa chính xác'}
      </p>
      <OptionsResult
        type={question.type}
        options={question.options ?? []}
        selectedKeys={feedback.selectedKeys}
        correctKeys={feedback.skipped ? null : feedback.correctKeys}
        isCorrect={feedback.isCorrect}
      />
      {feedback.explanation ? <Explanation text={feedback.explanation} /> : null}
      <div className="flex flex-wrap items-center justify-end gap-2">
        <Button variant="link" size="s" className="px-2" onClick={onRewatch}>
          <RotateCcw />
          Xem lại đoạn này
        </Button>
        <Button size="s" data-proceed onClick={onProceed}>
          Tiếp tục xem
          <ArrowRight />
        </Button>
      </div>
    </>
  )
}

/** Tab and Shift+Tab go round the question instead of leaving it. */
function trapFocus(event: React.KeyboardEvent, root: HTMLElement | null) {
  if (!root) return
  const items = [...root.querySelectorAll<HTMLElement>(FOCUSABLE)].filter(
    (el) => !el.hasAttribute('disabled') && el.offsetParent !== null,
  )
  if (items.length === 0) {
    event.preventDefault()
    return
  }
  const first = items[0]
  const last = items[items.length - 1]
  const active = document.activeElement
  if (event.shiftKey && (active === first || active === root)) {
    event.preventDefault()
    last.focus()
  } else if (!event.shiftKey && active === last) {
    event.preventDefault()
    first.focus()
  }
}
