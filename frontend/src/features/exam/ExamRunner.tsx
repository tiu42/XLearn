import { useEffect, useEffectEvent, useState, useSyncExternalStore, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import { ArrowRight, ClipboardCheck, Clock, Flag, Shield, WifiOff } from 'lucide-react'

import logoIcon from '@/assets/brand/logo-icon.svg'
import { Pill } from '@/components/app/course/Pill'
import { EmptyState } from '@/components/app/EmptyState'
import { Button } from '@/components/ui/button'
import { answerHint, isAnswered, type Answer } from '@/features/question/answer'
import {
  AnswerSaver,
  forgetStored,
  storedChanges,
  useSaveState,
  type Change,
} from '@/features/question/answerAutosave'
import { CELL, type CellState } from '@/features/question/cells'
import { QuestionCell } from '@/features/question/QuestionCell'
import { QuestionRenderer } from '@/features/question/QuestionRenderer'
import { formatRemaining, useCountdown } from '@/features/question/use-countdown'
import { ApiError, errorMessage } from '@/lib/problem'
import { cn } from '@/lib/utils'

import {
  examAttemptQuery,
  saveExamAnswer,
  sebRequiredTitle,
  useSubmitExamAttempt,
  type ExamAttemptQuestion,
  type ExamAttemptView,
} from './api'
import { formatPoints, formatTime } from './format'
import type { ExamSubmitted } from './history'
import { SebRequired } from './SebRequired'
import { SubmitExamDialog } from './SubmitExamDialog'

export type ExamRunnerSearch = { q?: number }

/** Where the answers the server has not confirmed wait, per attempt (UC-11 4b). */
const storeKey = (attemptId: string) => `xl_exam_answers:${attemptId}`

type Props = { examId: string; attemptId: string; search: ExamRunnerSearch }

/**
 * SCR-L11 Làm bài thi (UC-11 steps 4–5; Figma 318:18639, 365:22539). The server keeps the
 * clock: the countdown follows its deadline, and an attempt past it is submitted on the next
 * request (4a). No AI here, and nothing on this page can reach it (NFR-AI-08).
 */
export function ExamAttemptPage({ examId, attemptId, search }: Props) {
  const navigate = useNavigate()
  const query = useQuery(examAttemptQuery(attemptId))
  const attempt = query.data
  const over = attempt !== undefined && attempt.status !== 'IN_PROGRESS'

  // Submitted elsewhere, or its time ran out while away: on to its result (UC-12).
  useEffect(() => {
    if (over) {
      forgetStored(storeKey(attemptId))
      void navigate({
        to: '/exams/$examId/attempts/$attemptId/review',
        params: { examId, attemptId },
        replace: true,
        state: { examSubmitted: 'CLOSED' },
      })
    }
  }, [over, navigate, examId, attemptId])

  if (!attempt || over) {
    if (!query.isError) return <PageSkeleton />
    const sebTitle = sebRequiredTitle(query.error)
    if (sebTitle !== null) return <Centered><SebRequired title={sebTitle} /></Centered>
    return (
      <Centered>
        <AttemptError examId={examId} error={query.error} onRetry={() => void query.refetch()} />
      </Centered>
    )
  }
  if (attempt.examId !== examId) {
    return (
      <Centered>
        <AttemptError examId={examId} error={new ApiError(404, null)} onRetry={() => {}} />
      </Centered>
    )
  }
  return <Runner attempt={attempt} receivedAt={attempt.receivedAt} search={search} />
}

function Centered({ children }: { children: ReactNode }) {
  return <div className="flex min-h-dvh items-center justify-center bg-background p-6">{children}</div>
}

function AttemptError({
  examId,
  error,
  onRetry,
}: {
  examId: string
  error: Error
  onRetry: () => void
}) {
  const backToExam = (
    <Button asChild variant="outline" size="m" className="bg-surface">
      <Link to="/exams/$examId" params={{ examId }}>
        Về chi tiết kỳ thi
      </Link>
    </Button>
  )
  if (!(error instanceof ApiError) || error.status >= 500) {
    return (
      <EmptyState
        icon={<ClipboardCheck />}
        title="Không tải được bài thi"
        description="Đồng hồ vẫn chạy trên máy chủ. Kiểm tra kết nối mạng rồi thử lại."
        action={
          <Button size="m" onClick={onRetry}>
            Thử lại
          </Button>
        }
      />
    )
  }
  return (
    <EmptyState
      icon={<ClipboardCheck />}
      title={error.status === 404 ? 'Không tìm thấy lượt làm' : 'Bạn chưa mở được lượt làm này'}
      description={
        error.status === 404 ? 'Lượt làm không tồn tại hoặc không phải của bạn.' : errorMessage(error)
      }
      action={backToExam}
    />
  )
}

type Local = { answer: Answer | null; flagged: boolean }

function Runner({
  attempt,
  receivedAt,
  search,
}: {
  attempt: ExamAttemptView
  receivedAt: number
  search: ExamRunnerSearch
}) {
  const navigate = useNavigate()
  const submit = useSubmitExamAttempt(attempt.examId)
  const [finishing, setFinishing] = useState<ExamSubmitted | null>(null)
  const [confirming, setConfirming] = useState(false)
  const [submitError, setSubmitError] = useState<string | null>(null)
  const online = useOnline()

  // What the server had, then what an earlier visit could not send.
  const [local, setLocal] = useState<Record<number, Local>>(() => {
    const stored = storedChanges(storeKey(attempt.id))
    return Object.fromEntries(
      attempt.questions.map((q) => {
        const change = stored[q.position]
        return [
          q.position,
          {
            answer: change && 'response' in change ? (change.response ?? null) : q.response,
            flagged: change?.flagged ?? q.flagged,
          },
        ]
      }),
    )
  })

  const [saver] = useState(
    () =>
      new AnswerSaver(storeKey(attempt.id), attempt.lastSavedAt, (position, value) =>
        saveExamAnswer(attempt.id, position, value),
      ),
  )
  useEffect(() => {
    saver.start()
    return () => saver.stop()
  }, [saver])
  const saved = useSaveState(saver)

  const finish = async (why: ExamSubmitted) => {
    if (submit.isPending) return
    setSubmitError(null)
    if (why !== 'LEARNER') setFinishing(why)
    try {
      await saver.flush()
    } catch {
      // Time is up: the server keeps what reached it before the deadline.
      if (why === 'LEARNER') {
        setSubmitError('Chưa lưu được một số câu trả lời. Kiểm tra mạng rồi thử lại.')
        return
      }
    }
    submit.mutate(attempt.id, {
      onSuccess: () => {
        forgetStored(storeKey(attempt.id))
        void navigate({
          to: '/exams/$examId/attempts/$attemptId/review',
          params: { examId: attempt.examId, attemptId: attempt.id },
          replace: true,
          state: { examSubmitted: why },
        })
      },
      onError: (error) => setSubmitError(errorMessage(error)),
    })
  }

  // Submitted elsewhere, or out of time while saving (409 ATTEMPT_CLOSED).
  const onClosed = useEffectEvent(() => void finish('CLOSED'))
  useEffect(() => {
    const unsubscribe = saver.subscribe(() => {
      if (saver.getSnapshot().state === 'closed') onClosed()
    })
    return () => void unsubscribe()
  }, [saver])

  const remaining = useCountdown(attempt.deadlineAt, attempt.serverNow, receivedAt, () =>
    void finish('TIME'),
  )

  const questions = attempt.questions
  const position = Math.min(Math.max(search.q ?? 1, 1), questions.length)
  const go = (q: number) => navigate({ to: '.', search: { q }, replace: true, resetScroll: true })

  const change = (pos: number, value: Change) => {
    setLocal((prev) => ({
      ...prev,
      [pos]: {
        answer: 'response' in value ? (value.response ?? null) : prev[pos].answer,
        flagged: value.flagged ?? prev[pos].flagged,
      },
    }))
    saver.change(pos, value)
  }

  const answered = questions.filter((q) => isAnswered(local[q.position].answer)).length
  const flagged = questions.filter((q) => local[q.position].flagged).length
  const unanswered = questions
    .filter((q) => !isAnswered(local[q.position].answer))
    .map((q) => q.position)

  const savedLine =
    saved.state === 'saving'
      ? 'Đang lưu…'
      : saved.state === 'failed'
        ? 'Chưa lưu được, đang thử lại'
        : saved.lastSavedAt
          ? `Đã lưu tự động · ${formatTime(saved.lastSavedAt)}`
          : 'Bài làm được lưu tự động'

  const busy = finishing !== null || submit.isPending || submit.isSuccess
  const bar = (
    <ExamBar
      attempt={attempt}
      savedLine={busy ? null : savedLine}
      remaining={remaining}
      offline={!online || saved.state === 'failed'}
      onSubmit={busy ? null : () => setConfirming(true)}
    />
  )

  if (finishing && finishing !== 'LEARNER') {
    return (
      <Page bar={bar}>
        <section
          role="status"
          className="flex w-full max-w-[560px] flex-col gap-3 rounded-2xl border bg-surface p-8"
        >
          <h1 className="text-lg leading-[26px] font-semibold tracking-[-0.18px]">
            {finishing === 'TIME' ? 'Đã hết giờ làm bài' : 'Lượt làm đã kết thúc'}
          </h1>
          <p className="text-sm leading-[21px] text-text-secondary">
            {submitError ?? 'Đang nộp bài, các câu trả lời đã lưu được giữ nguyên…'}
          </p>
          {submitError ? (
            <Button size="m" className="self-start" onClick={() => void finish(finishing)}>
              Thử lại
            </Button>
          ) : null}
        </section>
      </Page>
    )
  }

  const current = questions.find((q) => q.position === position)
  return (
    <Page bar={bar}>
      {current ? (
        <QuestionCard
          key={current.position}
          attemptId={attempt.id}
          question={current}
          local={local[current.position]}
          isLast={current.position === questions.length}
          onChange={(value) => change(current.position, value)}
          onPrevious={() => void go(current.position - 1)}
          onNext={() => void go(current.position + 1)}
          onSubmit={() => setConfirming(true)}
        />
      ) : null}
      <Navigator
        cells={questions.map((q) => ({
          position: q.position,
          state: cellState(q.position === position, local[q.position]),
        }))}
        answered={answered}
        flagged={flagged}
        onPick={(q) => void go(q)}
      />
      <SubmitExamDialog
        open={confirming}
        onOpenChange={(open) => {
          setConfirming(open)
          if (!open) setSubmitError(null)
        }}
        answered={answered}
        unanswered={unanswered}
        flagged={flagged}
        error={submitError}
        submitting={submit.isPending}
        onSubmit={() => void finish('LEARNER')}
      />
    </Page>
  )
}

/** Figma: the current question first, then a flag, then answered or not. */
function cellState(current: boolean, local: Local): CellState {
  if (current) return 'current'
  if (local.flagged) return 'flagged'
  return isAnswered(local.answer) ? 'answered' : 'empty'
}

function useOnline(): boolean {
  return useSyncExternalStore(
    (onChange) => {
      window.addEventListener('online', onChange)
      window.addEventListener('offline', onChange)
      return () => {
        window.removeEventListener('online', onChange)
        window.removeEventListener('offline', onChange)
      }
    },
    () => navigator.onLine,
  )
}

function Page({ bar, children }: { bar: ReactNode; children: ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col bg-background">
      {bar}
      <main className="flex flex-1 flex-col items-center gap-6 px-4 py-6 sm:px-12 sm:py-8 lg:flex-row lg:items-start lg:justify-center">
        {children}
      </main>
    </div>
  )
}

/** "Exam Top Bar" (Figma 318:18640): the exam, the save line, the clock and Nộp bài. */
function ExamBar({
  attempt,
  savedLine,
  remaining,
  offline,
  onSubmit,
}: {
  attempt: ExamAttemptView
  savedLine: string | null
  remaining: number | null
  offline: boolean
  onSubmit: (() => void) | null
}) {
  return (
    <header className="sticky top-0 z-20">
      <div className="flex min-h-[72px] items-center justify-between gap-4 border-b bg-surface px-4 py-2 sm:px-8">
        <div className="flex min-w-0 items-center gap-4">
          <img src={logoIcon} alt="XLearn" className="size-8 shrink-0" />
          <span aria-hidden className="hidden h-7 w-px shrink-0 bg-border sm:block" />
          <div className="flex min-w-0 flex-col gap-0.5">
            {attempt.courseTitle ? (
              <p className="truncate text-[13px] leading-5 text-muted-foreground">
                {attempt.courseTitle}
              </p>
            ) : null}
            <h1 className="truncate text-sm leading-[21px] font-semibold">{attempt.examTitle}</h1>
          </div>
          {attempt.requireSeb ? (
            <span className="hidden xl:inline-flex">
              <Pill>Đang chạy trong Safe Exam Browser</Pill>
            </span>
          ) : null}
        </div>
        <div className="flex shrink-0 items-center gap-4">
          {savedLine ? (
            <p
              aria-live="polite"
              className="hidden text-[13px] leading-5 text-muted-foreground md:block"
            >
              {savedLine}
            </p>
          ) : null}
          {remaining !== null ? (
            <div
              role="timer"
              aria-label={`Còn ${formatRemaining(remaining)}`}
              className="flex items-center gap-2 rounded-[10px] bg-brand-subtle px-3.5 py-2 text-primary-700"
            >
              <Clock className="size-[18px]" aria-hidden />
              <span className="text-lg leading-[26px] font-semibold tracking-[-0.18px] tabular-nums">
                {formatRemaining(remaining)}
              </span>
              <span className="hidden text-[13px] leading-5 sm:inline">còn lại</span>
            </div>
          ) : null}
          <Button size="m" disabled={!onSubmit} onClick={() => onSubmit?.()}>
            Nộp bài
          </Button>
        </div>
      </div>
      {offline ? (
        // 5.10: a fixed banner while offline; answers wait on the device and go out later.
        <div
          role="status"
          className="flex items-center justify-center gap-2 border-b border-warning/30 bg-warning-subtle px-4 py-2 text-[13px] leading-5 text-warning"
        >
          <WifiOff className="size-4 shrink-0" aria-hidden />
          Mất kết nối — câu trả lời được lưu tạm trên máy và tự gửi khi có mạng.
        </div>
      ) : null}
    </header>
  )
}

function QuestionCard({
  attemptId,
  question,
  local,
  isLast,
  onChange,
  onPrevious,
  onNext,
  onSubmit,
}: {
  attemptId: string
  question: ExamAttemptQuestion
  local: Local
  isLast: boolean
  onChange: (change: Change) => void
  onPrevious: () => void
  onNext: () => void
  onSubmit: () => void
}) {
  const { position, points } = question
  const stemId = `cau-${position}-de`
  return (
    <section
      aria-labelledby={stemId}
      className="flex w-full max-w-[800px] min-w-0 flex-col gap-5 rounded-2xl border bg-surface p-5 sm:p-8 lg:w-[800px]"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="flex flex-wrap items-baseline gap-x-2.5">
          <span className="text-base leading-6 font-semibold text-primary-700">Câu {position}</span>
          <span className="text-[13px] leading-5 text-muted-foreground">
            {formatPoints(points)} điểm · {answerHint(question.question.type)}
          </span>
        </p>
        <Button
          variant="ghost"
          size="s"
          aria-pressed={local.flagged}
          className={cn('px-3', local.flagged ? 'text-warning' : 'text-text-secondary')}
          onClick={() => onChange({ flagged: !local.flagged })}
        >
          {local.flagged ? 'Bỏ đánh dấu' : 'Đánh dấu xem lại'}
          <Flag className={cn(local.flagged && 'fill-current')} />
        </Button>
      </div>
      <p
        id={stemId}
        className="text-lg leading-[26px] font-semibold tracking-[-0.18px] whitespace-pre-line wrap-anywhere"
      >
        {question.question.stem}
      </p>
      <QuestionRenderer
        name={`${attemptId}-${position}`}
        type={question.question.type}
        options={question.question.options}
        answer={local.answer}
        labelledBy={stemId}
        onChange={(answer) => onChange({ response: answer })}
      />
      <div className="flex items-center justify-between gap-3 pt-2">
        <Button
          variant="outline"
          size="m"
          className="border-input bg-surface"
          disabled={position === 1}
          onClick={onPrevious}
        >
          Câu trước
        </Button>
        {isLast ? (
          <Button size="m" onClick={onSubmit}>
            Nộp bài
          </Button>
        ) : (
          <Button size="m" onClick={onNext}>
            Câu tiếp theo
            <ArrowRight />
          </Button>
        )}
      </div>
    </section>
  )
}

const LEGEND: [CellState, string][] = [
  ['answered', 'Đã trả lời'],
  ['current', 'Câu hiện tại'],
  ['flagged', 'Đánh dấu xem lại'],
  ['empty', 'Chưa trả lời'],
]

/** "Question Navigator" (Figma 318:18671): progress, every question, legend, the no-AI note. */
function Navigator({
  cells,
  answered,
  flagged,
  onPick,
}: {
  cells: { position: number; state: CellState }[]
  answered: number
  flagged: number
  onPick: (position: number) => void
}) {
  const total = cells.length
  return (
    <nav
      aria-label="Danh sách câu hỏi"
      className="flex w-full max-w-[800px] flex-col gap-4 rounded-2xl border bg-surface p-6 lg:w-[320px] lg:shrink-0"
    >
      <h2 className="text-base leading-6 font-semibold">Danh sách câu hỏi</h2>
      <div className="flex flex-col gap-2">
        <div className="flex items-baseline justify-between">
          <span className="text-[13px] leading-5 text-text-secondary">Đã trả lời</span>
          <span className="text-sm leading-[21px] font-semibold tabular-nums">
            {answered} / {total}
          </span>
        </div>
        <div
          role="progressbar"
          aria-label="Số câu đã trả lời"
          aria-valuemin={0}
          aria-valuemax={total}
          aria-valuenow={answered}
          className="h-1.5 overflow-hidden rounded bg-subtle"
        >
          <div
            className="h-full rounded bg-primary transition-[width]"
            style={{ width: total ? `${(answered / total) * 100}%` : 0 }}
          />
        </div>
      </div>
      <ol className="grid grid-cols-[repeat(auto-fill,40px)] gap-2">
        {cells.map(({ position, state }) => (
          <li key={position}>
            <QuestionCell position={position} state={state} onPick={onPick} />
          </li>
        ))}
      </ol>
      <ul className="flex flex-col gap-2 pt-1">
        {LEGEND.map(([state, label]) => (
          <li key={state} className="flex items-center gap-2 text-[13px] leading-5 text-text-secondary">
            <span aria-hidden className={cn('size-4 rounded-[10px] border', CELL[state])} />
            {state === 'flagged' ? `${label} (${flagged})` : label}
          </li>
        ))}
      </ul>
      <p className="flex gap-2 rounded-[10px] bg-subtle px-3 py-2.5 text-[13px] leading-5 text-text-secondary">
        <Shield className="mt-0.5 size-4 shrink-0" aria-hidden />
        Khi hết giờ, bài thi sẽ tự động nộp.
      </p>
    </nav>
  )
}

/** Nothing during the first 300 ms (5.10); the clock starts only once the paper shows. */
function PageSkeleton() {
  return (
    <div
      role="status"
      aria-label="Đang tải bài thi"
      className="flex min-h-dvh animate-in flex-col bg-background delay-300 fill-mode-both fade-in-0"
    >
      <div className="h-[72px] border-b bg-surface" />
      <div className="flex flex-col items-center gap-6 px-4 py-8 lg:flex-row lg:items-start lg:justify-center">
        <div className="h-[380px] w-full max-w-[800px] animate-pulse rounded-2xl border bg-subtle" />
        <div className="h-[420px] w-full max-w-[800px] animate-pulse rounded-2xl border bg-subtle lg:w-[320px]" />
      </div>
    </div>
  )
}
