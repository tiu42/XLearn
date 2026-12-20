import { useEffect, useEffectEvent, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import { ArrowRight, Flag } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { Button } from '@/components/ui/button'
import type { CourseDetail } from '@/features/catalog/api'
import { lessonQuery } from '@/features/lesson/api'
import { CourseLoader, LessonFrame } from '@/features/lesson/LessonFrame'
import { ContentSkeleton, LoadFailed } from '@/features/lesson/LessonStates'
import { answerHint, isAnswered, type Answer } from '@/features/question/answer'
import { QuestionRenderer } from '@/features/question/QuestionRenderer'
import { ApiError, errorMessage } from '@/lib/problem'
import { cn } from '@/lib/utils'

import {
  AnswerSaver,
  forgetStored,
  storedChanges,
  useSaveState,
  type Change,
} from '@/features/question/answerAutosave'
import { formatRemaining, useCountdown } from '@/features/question/use-countdown'
import { QuestionNavCard } from '@/features/question/QuestionNavCard'

import { quizAttemptQuery, saveAnswer, useSubmitAttempt, type QuizAttempt } from './api'
import { formatClock } from './format'
import { QuizSidePanel, type CellState } from './QuizNav'
import { QuizTitle } from './QuizParts'
import { QuizSummary } from './QuizSummary'

export type RunnerSearch = { q?: number; summary?: boolean }

/** Where the answers the server has not confirmed wait, per attempt. */
const storeKey = (attemptId: string) => `xl_quiz_answers:${attemptId}`

type Props = {
  slug: string
  lessonId: string
  attemptId: string
  search: RunnerSearch
}

/** SCR-L08 taking an attempt (UC-08 steps 3–4; Figma 410:23204, 410:23302). No AI here. */
export function QuizAttemptPage(props: Props) {
  return (
    <CourseLoader slug={props.slug}>
      {(course) => <AttemptLoader course={course} {...props} />}
    </CourseLoader>
  )
}

function AttemptLoader({ course, lessonId, attemptId, search }: Props & { course: CourseDetail }) {
  const navigate = useNavigate()
  const query = useQuery(quizAttemptQuery(attemptId))
  const lesson = useQuery(lessonQuery(lessonId))
  const attempt = query.data
  const submitted = attempt?.status === 'SUBMITTED'

  useEffect(() => {
    if (submitted) {
      forgetStored(storeKey(attemptId))
      void navigate({
        to: '/learn/$slug/lessons/$lessonId/attempts/$attemptId/review',
        params: { slug: course.slug, lessonId, attemptId },
        replace: true,
      })
    }
  }, [submitted, navigate, course.slug, lessonId, attemptId])

  let content
  if (!attempt || submitted) {
    content = query.isError ? (
      <AttemptError course={course} lessonId={lessonId} error={query.error} onRetry={() => void query.refetch()} />
    ) : (
      <ContentSkeleton />
    )
  } else if (attempt.lessonId !== lessonId) {
    content = <AttemptError course={course} lessonId={lessonId} error={new ApiError(404, null)} onRetry={() => {}} />
  } else {
    return (
      <Runner
        course={course}
        lessonId={lessonId}
        title={lesson.data?.title ?? ''}
        attempt={attempt}
        receivedAt={attempt.receivedAt}
        search={search}
      />
    )
  }
  return (
    <LessonFrame course={course} lessonId={lessonId}>
      {content}
    </LessonFrame>
  )
}

function AttemptError({
  course,
  lessonId,
  error,
  onRetry,
}: {
  course: CourseDetail
  lessonId: string
  error: Error
  onRetry: () => void
}) {
  if (!(error instanceof ApiError) || error.status >= 500) return <LoadFailed onRetry={onRetry} />
  return (
    <EmptyState
      title={error.status === 404 ? 'Không tìm thấy lượt làm' : 'Bạn chưa mở được lượt làm này'}
      description={error.status === 404 ? 'Lượt làm không tồn tại hoặc không phải của bạn.' : errorMessage(error)}
      action={
        <Button asChild size="m">
          <Link to="/learn/$slug/lessons/$lessonId" params={{ slug: course.slug, lessonId }}>
            Về trang quiz
          </Link>
        </Button>
      }
    />
  )
}

type Local = { answer: Answer | null; flagged: boolean }

function Runner({
  course,
  lessonId,
  title,
  attempt,
  receivedAt,
  search,
}: {
  course: CourseDetail
  lessonId: string
  title: string
  attempt: QuizAttempt
  receivedAt: number
  search: RunnerSearch
}) {
  const navigate = useNavigate()
  const submit = useSubmitAttempt(lessonId, course.slug)
  const [finishing, setFinishing] = useState<'time' | 'closed' | null>(null)
  const [submitError, setSubmitError] = useState<string | null>(null)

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

  const toReview = () =>
    navigate({
      to: '/learn/$slug/lessons/$lessonId/attempts/$attemptId/review',
      params: { slug: course.slug, lessonId, attemptId: attempt.id },
      replace: true,
    })

  const finish = async (why: 'learner' | 'time' | 'closed') => {
    if (submit.isPending) return
    setSubmitError(null)
    if (why !== 'learner') setFinishing(why)
    try {
      await saver.flush()
    } catch {
      // Time is up: the server keeps what reached it before the deadline.
      if (why === 'learner') {
        setSubmitError('Chưa lưu được một số câu trả lời. Kiểm tra mạng rồi thử lại.')
        return
      }
    }
    submit.mutate(attempt.id, {
      onSuccess: () => {
        forgetStored(storeKey(attempt.id))
        void toReview()
      },
      onError: (error) => setSubmitError(errorMessage(error)),
    })
  }
  const [saver] = useState(
    () =>
      new AnswerSaver(storeKey(attempt.id), attempt.lastSavedAt, (position, value) =>
        saveAnswer(attempt.id, position, value),
      ),
  )
  useEffect(() => {
    saver.start()
    return () => saver.stop()
  }, [saver])
  const saved = useSaveState(saver)

  // Submitted elsewhere or out of time while saving: show the result.
  const onClosed = useEffectEvent(() => void finish('closed'))
  useEffect(() => {
    const unsubscribe = saver.subscribe(() => {
      if (saver.getSnapshot().state === 'closed') onClosed()
    })
    return () => void unsubscribe()
  }, [saver])

  const remaining = useCountdown(attempt.deadlineAt, attempt.serverNow, receivedAt, () =>
    void finish('time'),
  )

  const questions = attempt.questions
  const position = Math.min(Math.max(search.q ?? 1, 1), questions.length)
  const go = (next: RunnerSearch) =>
    navigate({ to: '.', search: next, replace: true, resetScroll: true })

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

  const cellState = (pos: number): CellState => {
    if (!search.summary && pos === position) return 'current'
    if (local[pos].flagged) return 'flagged'
    return isAnswered(local[pos].answer) ? 'answered' : 'empty'
  }

  const savedLine =
    saved.state === 'saving'
      ? 'Đang lưu…'
      : saved.state === 'failed'
        ? 'Chưa lưu được, đang thử lại'
        : saved.lastSavedAt
          ? `Đã lưu tự động lúc ${formatClock(saved.lastSavedAt)}`
          : 'Câu trả lời được lưu tự động'

  const navCard = (
    <QuestionNavCard
      title={remaining !== null ? 'Thời gian còn lại' : 'Câu hỏi'}
      aside={
        remaining !== null ? (
          <span
            role="timer"
            aria-label={`Còn ${formatRemaining(remaining)}`}
            className={cn(
              'text-sm leading-[21px] font-semibold tabular-nums',
              remaining < 60_000 ? 'text-primary' : 'text-primary-700',
            )}
          >
            {formatRemaining(remaining)}
          </span>
        ) : null
      }
      cells={questions.map((q) => ({ position: q.position, state: cellState(q.position) }))}
      onPick={(q) => void go({ q })}
      footer={
        search.summary ? (
          <button
            type="button"
            onClick={() => void finish('learner')}
            disabled={submit.isPending}
            className="self-start rounded text-sm leading-[21px] font-semibold text-primary-700 outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            Nộp bài và kết thúc…
          </button>
        ) : (
          <button
            type="button"
            onClick={() => void go({ q: position, summary: true })}
            className="self-start rounded text-sm leading-[21px] font-semibold text-primary-700 outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            Hoàn thành lượt làm…
          </button>
        )
      }
    />
  )

  if (finishing || submit.isPending || submit.isSuccess) {
    return (
      <LessonFrame course={course} lessonId={lessonId}>
        <div role="status" className="flex flex-col gap-4">
          <QuizTitle title={title}>
            {finishing === 'time'
              ? 'Đã hết giờ làm bài. Đang nộp bài…'
              : finishing === 'closed'
                ? 'Lượt làm đã kết thúc. Đang mở kết quả…'
                : 'Đang nộp bài…'}
          </QuizTitle>
          {submitError ? (
            <p role="alert" className="text-sm text-primary-700">
              {submitError}{' '}
              <button type="button" className="font-semibold underline" onClick={() => void finish('closed')}>
                Thử lại
              </button>
            </p>
          ) : null}
        </div>
      </LessonFrame>
    )
  }

  const current = questions.find((q) => q.position === position)
  return (
    <LessonFrame
      course={course}
      lessonId={lessonId}
      aside={<QuizSidePanel course={course} lessonId={lessonId} nav={navCard} />}
    >
      <div className="flex flex-col gap-6">
        <QuizTitle title={title}>
          {search.summary
            ? `Quiz · Lượt ${attempt.attemptNo} · Tóm tắt lượt làm`
            : `Quiz · ${savedLine}`}
        </QuizTitle>
        <div className="lg:hidden">{navCard}</div>
        {search.summary ? (
          <QuizSummary
            questions={questions.map((q) => ({
              position: q.position,
              answered: isAnswered(local[q.position].answer),
              flagged: local[q.position].flagged,
            }))}
            deadlineAt={attempt.deadlineAt}
            error={submitError}
            submitting={submit.isPending}
            onPick={(q) => void go({ q })}
            onBack={() => void go({ q: position })}
            onSubmit={() => void finish('learner')}
          />
        ) : current ? (
          <QuestionCard
            key={current.position}
            attemptId={attempt.id}
            position={current.position}
            points={current.points}
            question={current.question}
            local={local[current.position]}
            isLast={current.position === questions.length}
            onChange={(value) => change(current.position, value)}
            onPrevious={() => void go({ q: current.position - 1 })}
            onNext={() =>
              void go(
                current.position === questions.length
                  ? { q: current.position, summary: true }
                  : { q: current.position + 1 },
              )
            }
          />
        ) : null}
      </div>
    </LessonFrame>
  )
}

const POINTS = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 })

function QuestionCard({
  attemptId,
  position,
  points,
  question,
  local,
  isLast,
  onChange,
  onPrevious,
  onNext,
}: {
  attemptId: string
  position: number
  points: number
  question: QuizAttempt['questions'][number]['question']
  local: Local
  isLast: boolean
  onChange: (change: Change) => void
  onPrevious: () => void
  onNext: () => void
}) {
  const stemId = `cau-${position}-de`
  return (
    <section
      aria-labelledby={stemId}
      className="flex flex-col gap-5 rounded-2xl border bg-surface p-5 sm:p-8"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="flex flex-wrap items-baseline gap-x-2.5">
          <span className="text-base leading-6 font-semibold text-primary-700">Câu {position}</span>
          <span className="text-[13px] leading-5 text-muted-foreground">
            {POINTS.format(points)} điểm · {answerHint(question.type)}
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
        {question.stem}
      </p>
      <QuestionRenderer
        name={`${attemptId}-${position}`}
        type={question.type}
        options={question.options}
        answer={local.answer}
        labelledBy={stemId}
        onChange={(answer) => onChange({ response: answer })}
      />
      <div className="flex items-center justify-between gap-3 pt-2">
        {position > 1 ? (
          <Button variant="outline" size="m" className="border-input bg-surface" onClick={onPrevious}>
            Câu trước
          </Button>
        ) : (
          <span />
        )}
        <Button size="m" onClick={onNext}>
          {isLast ? 'Hoàn thành lượt làm' : 'Câu tiếp theo'}
          <ArrowRight />
        </Button>
      </div>
    </section>
  )
}
