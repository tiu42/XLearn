import { useEffect, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import { ArrowRight } from 'lucide-react'

import { Pill } from '@/components/app/course/Pill'
import { EmptyState } from '@/components/app/EmptyState'
import { Button } from '@/components/ui/button'
import type { CourseDetail } from '@/features/catalog/api'
import { lessonQuery } from '@/features/lesson/api'
import { CourseLoader, LessonFrame } from '@/features/lesson/LessonFrame'
import { ContentSkeleton, LoadFailed } from '@/features/lesson/LessonStates'
import { ChoiceIndicator } from '@/features/question/QuestionRenderer'
import { ApiError } from '@/lib/problem'
import { cn } from '@/lib/utils'

import { quizReviewQuery, type QuizAttemptResult, type ReviewQuestion } from './api'
import { formatDateTime, formatScore, formatSpent, formatTimeDate, GRADING_LABEL } from './format'
import { QuizNavCard, QuizSidePanel, type CellState } from './QuizNav'
import { ActionBox, InfoTable, QuizTitle, SectionTitle } from './QuizParts'

type Props = { slug: string; lessonId: string; attemptId: string }

/** SCR-L08 result and review (UC-08 steps 5–6; Figma 328:14896, 328:15148). No AI here. */
export function QuizReviewPage(props: Props) {
  return (
    <CourseLoader slug={props.slug}>
      {(course) => <ReviewLoader course={course} {...props} />}
    </CourseLoader>
  )
}

function ReviewLoader({ course, lessonId, attemptId }: Props & { course: CourseDetail }) {
  const navigate = useNavigate()
  const query = useQuery(quizReviewQuery(attemptId))
  const lesson = useQuery(lessonQuery(lessonId))
  const result = query.data
  const toIntro = { to: '/learn/$slug/lessons/$lessonId', params: { slug: course.slug, lessonId } } as const
  const error = query.error
  const inProgress = error instanceof ApiError && error.code === 'ATTEMPT_IN_PROGRESS'

  // Not submitted yet: back to answering it.
  useEffect(() => {
    if (inProgress) {
      void navigate({
        to: '/learn/$slug/lessons/$lessonId/attempts/$attemptId',
        params: { slug: course.slug, lessonId, attemptId },
        replace: true,
      })
    }
  }, [inProgress, navigate, course.slug, lessonId, attemptId])

  if (!result) {
    let content = <ContentSkeleton />
    if (inProgress) {
      // the effect above leaves the page
    } else if (error instanceof ApiError && error.status === 404) {
      content = (
        <EmptyState
          title="Không tìm thấy lượt làm"
          description="Lượt làm không tồn tại hoặc không phải của bạn."
          action={
            <Button asChild size="m">
              <Link {...toIntro}>Về trang quiz</Link>
            </Button>
          }
        />
      )
    } else if (error) {
      content = <LoadFailed onRetry={() => void query.refetch()} />
    }
    return (
      <LessonFrame course={course} lessonId={lessonId}>
        {content}
      </LessonFrame>
    )
  }

  const questions = result.questions ?? []
  const shown = result.reviewAvailable && questions.length > 0
  const scrollTo = (position: number) =>
    document.getElementById(`cau-${position}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  const nav = shown ? (
    <QuizNavCard
      title="Kết quả"
      aside={
        result.correctCount !== null ? (
          <span className="text-sm leading-[21px] font-semibold text-success">
            {result.correctCount} / {result.questionCount}
          </span>
        ) : null
      }
      cells={questions.map((q) => ({ position: q.position, state: cellState(q) }))}
      onPick={scrollTo}
      footer={
        <Link
          {...toIntro}
          className="self-start rounded text-sm leading-[21px] font-semibold text-primary-700 outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          Hoàn thành xem lại
        </Link>
      }
    />
  ) : null

  return (
    <LessonFrame
      course={course}
      lessonId={lessonId}
      aside={nav ? <QuizSidePanel course={course} lessonId={lessonId} nav={nav} /> : undefined}
    >
      <div className="flex flex-col gap-6">
        <QuizTitle title={lesson.data?.title ?? ''}>
          Quiz · Lượt {result.attempt.attemptNo} · {shown ? 'Xem lại bài làm' : 'Kết quả'}
        </QuizTitle>
        <InfoTable rows={infoRows(result)} />
        <ReviewNote result={result} />
        {shown ? (
          <section className="flex flex-col gap-4">
            <SectionTitle>Bài làm của bạn</SectionTitle>
            {questions.map((q) => (
              <ReviewCard key={q.position} item={q} />
            ))}
          </section>
        ) : null}
        <RetryBox result={result} toIntro={toIntro} />
      </div>
    </LessonFrame>
  )
}

function cellState(q: ReviewQuestion): CellState {
  if (q.isCorrect === true) return 'right'
  if (q.isCorrect === false) return 'wrong'
  return 'done'
}

function outOf(score: number, max: number) {
  return `${formatScore(score)} / ${formatScore(max)}`
}

function infoRows(result: QuizAttemptResult): [string, ReactNode][] {
  const a = result.attempt
  const end = a.submittedAt ?? a.startedAt
  return [
    ['Bắt đầu lúc', formatDateTime(a.startedAt)],
    ['Trạng thái', a.autoSubmitted ? 'Tự nộp khi hết giờ' : 'Đã nộp'],
    ['Hoàn thành lúc', formatDateTime(end)],
    ['Thời gian làm', formatSpent(a.startedAt, end)],
    ['Điểm', a.score !== null ? outOf(a.score, a.maxScore) : '–'],
    [
      'Lượt đã dùng',
      result.maxAttempts === null
        ? `${result.attemptsUsed}`
        : `${result.attemptsUsed} / ${result.maxAttempts}`,
    ],
  ]
}

/** Why the questions are not shown (UC-08 6, review settings). */
function ReviewNote({ result }: { result: QuizAttemptResult }) {
  if (result.reviewAvailable && result.questions?.length) return null
  const text = result.reviewAvailableAt
    ? `Bạn xem lại được bài làm từ ${formatTimeDate(result.reviewAvailableAt)}, khi quiz đóng.`
    : result.reviewAvailable
      ? null
      : 'Giảng viên không cho xem lại bài làm của quiz này. Bạn chỉ xem được điểm.'
  if (!text) return null
  return (
    <p className="rounded-lg bg-subtle px-3 py-2.5 text-[13px] leading-5 text-text-secondary">
      {text}
    </p>
  )
}

function RetryBox({
  result,
  toIntro,
}: {
  result: QuizAttemptResult
  toIntro: { to: '/learn/$slug/lessons/$lessonId'; params: { slug: string; lessonId: string } }
}) {
  const left = result.maxAttempts === null ? null : result.maxAttempts - result.attemptsUsed
  if (left === 0) {
    return (
      <div className="flex justify-end">
        <Button asChild variant="outline" size="m" className="bg-surface">
          <Link {...toIntro}>Về trang quiz</Link>
        </Button>
      </div>
    )
  }
  const method = GRADING_LABEL[result.gradingMethod].toLowerCase()
  return (
    <ActionBox
      title={
        result.lessonCompleted ? 'Muốn làm thêm để cải thiện điểm?' : 'Làm lại để cải thiện điểm'
      }
      description={
        left === null
          ? `Điểm bài quiz tính theo ${method}.`
          : `Còn ${left} lượt. Điểm bài quiz tính theo ${method}.`
      }
      action={
        <Button asChild size="m">
          <Link {...toIntro}>
            Về trang quiz
            <ArrowRight />
          </Link>
        </Button>
      }
    />
  )
}

const POINTS = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 })

type Mark = 'right' | 'wrong' | 'chosen' | 'plain'

const ROW: Record<Mark, string> = {
  right: 'border-[1.5px] border-success bg-success-subtle',
  wrong: 'border-[1.5px] border-primary bg-brand-subtle',
  chosen: 'border-[1.5px] border-primary bg-brand-subtle',
  plain: 'border bg-surface',
}

/**
 * One question of the review, as in the in-video question result (Figma 325:14959, 325:15146):
 * every option, the learner's choice and the right one marked, then the explanation. Fields
 * the review settings hide are null and simply not marked.
 */
function ReviewCard({ item }: { item: ReviewQuestion }) {
  const stemId = `cau-${item.position}-de`
  const isText = item.question.type === 'FILL' || item.question.type === 'SHORT_TEXT'
  return (
    <article
      id={`cau-${item.position}`}
      aria-labelledby={stemId}
      className="flex scroll-mt-[84px] flex-col gap-[18px] rounded-2xl border bg-surface p-5 sm:p-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm leading-[21px]">
          <span className="font-semibold text-primary-700">Câu {item.position}</span>
          <span className="text-muted-foreground">
            {' '}
            · {item.score !== null ? `${POINTS.format(item.score)}/` : ''}
            {POINTS.format(item.points)} điểm
          </span>
        </p>
        {item.isCorrect === true ? <Pill tone="success">Đúng</Pill> : null}
        {item.isCorrect === false ? (
          <Pill tone="brand">{item.response ? 'Sai' : 'Chưa trả lời'}</Pill>
        ) : null}
      </div>
      <p
        id={stemId}
        className="text-lg leading-[27px] font-semibold whitespace-pre-line wrap-anywhere"
      >
        {item.question.stem}
      </p>
      {isText ? <TextReview item={item} /> : <OptionsReview item={item} />}
      {item.explanation ? (
        <div className="flex flex-col gap-1 rounded-[10px] bg-panel px-4 py-3 text-[13px] leading-5">
          <p className="font-semibold">Giải thích</p>
          <p className="whitespace-pre-line text-muted-foreground wrap-anywhere">
            {item.explanation}
          </p>
        </div>
      ) : null}
    </article>
  )
}

function OptionsReview({ item }: { item: ReviewQuestion }) {
  const multi = item.question.type === 'MULTI'
  const chosen = new Set(item.response?.selectedKeys ?? [])
  // Without the right keys, a right answer still tells that every chosen key is right.
  const right = new Set(item.correctKeys ?? (item.isCorrect === true ? chosen : []))
  const known = item.correctKeys !== null || item.isCorrect !== null
  return (
    <ul className="flex flex-col gap-2.5" aria-label="Các đáp án">
      {(item.question.options ?? []).map((option) => {
        const isChosen = chosen.has(option.key)
        const isRight = right.has(option.key)
        const mark: Mark = isRight
          ? 'right'
          : isChosen
            ? known
              ? 'wrong'
              : 'chosen'
            : 'plain'
        const tag = isChosen
          ? isRight
            ? 'Bạn chọn · Đúng'
            : 'Bạn chọn'
          : isRight
            ? 'Đáp án đúng'
            : null
        return (
          <li
            key={option.key}
            className={cn('flex items-center gap-3 rounded-[10px] px-4 py-[13px]', ROW[mark])}
          >
            <ChoiceIndicator
              multi={multi}
              selected={isChosen || isRight}
              tone={isRight ? 'success' : 'brand'}
            />
            <span
              className={cn(
                'min-w-0 flex-1 text-sm leading-[21px] wrap-anywhere',
                isRight && 'font-medium',
              )}
            >
              {option.key}.&nbsp; {option.text}
            </span>
            {tag ? (
              <span
                className={cn(
                  'shrink-0 text-xs leading-4 font-semibold',
                  isRight ? 'text-success' : 'text-primary',
                )}
              >
                {tag}
              </span>
            ) : null}
          </li>
        )
      })}
    </ul>
  )
}

function TextReview({ item }: { item: ReviewQuestion }) {
  const answer = item.response?.textAnswer?.trim()
  const mark: Mark =
    item.isCorrect === true ? 'right' : item.isCorrect === false ? 'wrong' : 'chosen'
  return (
    <div className="flex flex-col gap-2.5">
      <div className={cn('flex items-center gap-3 rounded-[10px] px-4 py-[13px]', ROW[mark])}>
        <span className="min-w-0 flex-1 text-sm leading-[21px] wrap-anywhere">
          {answer || <span className="text-muted-foreground italic">Chưa trả lời</span>}
        </span>
        {answer ? (
          <span
            className={cn(
              'shrink-0 text-xs leading-4 font-semibold',
              mark === 'right' ? 'text-success' : 'text-primary',
            )}
          >
            {mark === 'right' ? 'Bạn trả lời · Đúng' : 'Bạn trả lời'}
          </span>
        ) : null}
      </div>
      {item.acceptedAnswers?.length ? (
        <div className="flex items-center gap-3 rounded-[10px] border-[1.5px] border-success bg-success-subtle px-4 py-[13px]">
          <span className="min-w-0 flex-1 text-sm leading-[21px] font-medium wrap-anywhere">
            {item.acceptedAnswers.join(' / ')}
          </span>
          <span className="shrink-0 text-xs leading-4 font-semibold text-success">
            Đáp án đúng
          </span>
        </div>
      ) : null}
    </div>
  )
}
