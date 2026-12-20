import { useEffect, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import { ArrowRight } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { Button } from '@/components/ui/button'
import type { CourseDetail } from '@/features/catalog/api'
import { lessonQuery } from '@/features/lesson/api'
import { CourseLoader, LessonFrame } from '@/features/lesson/LessonFrame'
import { ContentSkeleton, LoadFailed } from '@/features/lesson/LessonStates'
import { QuestionNavCard } from '@/features/question/QuestionNavCard'
import { ActionBox, InfoTable, SectionTitle } from '@/features/question/ResultParts'
import { reviewCellState } from '@/features/question/cells'
import { ReviewCard } from '@/features/question/ReviewCard'
import { ApiError } from '@/lib/problem'

import { quizReviewQuery, type QuizAttemptResult } from './api'
import { formatDateTime, formatScore, formatSpent, formatTimeDate, GRADING_LABEL } from './format'
import { QuizSidePanel } from './QuizNav'
import { QuizTitle } from './QuizParts'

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
    <QuestionNavCard
      title="Kết quả"
      aside={
        result.correctCount !== null ? (
          <span className="text-sm leading-[21px] font-semibold text-success">
            {result.correctCount} / {result.questionCount}
          </span>
        ) : null
      }
      cells={questions.map((q) => ({ position: q.position, state: reviewCellState(q) }))}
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
