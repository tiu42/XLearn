import { useEffect, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useLocation, useNavigate } from '@tanstack/react-router'
import { ChevronRight, CircleCheck, ClipboardCheck } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { formatDateTime, formatSpent, formatTimeDate } from '@/features/question/format'
import { QuestionNavCard } from '@/features/question/QuestionNavCard'
import { InfoTable, SectionTitle } from '@/features/question/ResultParts'
import { reviewCellState } from '@/features/question/cells'
import { ReviewCard } from '@/features/question/ReviewCard'
import { ApiError } from '@/lib/problem'

import { examReviewQuery, type ExamAttemptResult } from './api'
import { formatPoints } from './format'
import type { ExamSubmitted } from './history'

type Props = { examId: string; attemptId: string }

/**
 * SCR-L12 Kết quả thi (UC-12), laid out like the quiz result (UC-08, Figma 328:14896,
 * 328:15148) without the retry box: the attempt's figures, then its review if the instructor
 * allows it (off by default). The score waits for the instructor to publish it (2b). No AI on
 * exam screens.
 */
export function ExamResultPage({ examId, attemptId }: Props) {
  const navigate = useNavigate()
  const query = useQuery(examReviewQuery(attemptId))
  const result = query.data
  // Set by the attempt page when it hands over (UC-11 step 5, 4a).
  const submitted = useLocation({ select: (location) => location.state.examSubmitted })
  const error = query.error
  const inProgress = error instanceof ApiError && error.code === 'ATTEMPT_IN_PROGRESS'

  // Not submitted yet: back to answering it.
  useEffect(() => {
    if (inProgress) {
      void navigate({
        to: '/exams/$examId/attempts/$attemptId',
        params: { examId, attemptId },
        replace: true,
      })
    }
  }, [inProgress, navigate, examId, attemptId])

  if (!result) {
    if (!error || inProgress) return <Skeleton />
    return error instanceof ApiError && error.status === 404 ? (
      <EmptyState
        icon={<ClipboardCheck />}
        title="Không tìm thấy lượt làm"
        description="Lượt làm không tồn tại hoặc không phải của bạn."
        action={<BackToExam examId={examId} />}
      />
    ) : (
      <EmptyState
        icon={<ClipboardCheck />}
        title="Không tải được kết quả"
        description="Kiểm tra kết nối mạng rồi thử lại."
        action={
          <Button size="m" onClick={() => void query.refetch()}>
            Thử lại
          </Button>
        }
      />
    )
  }

  const questions = result.questions ?? []
  const shown = result.reviewAvailable && questions.length > 0
  const scrollTo = (position: number) =>
    document.getElementById(`cau-${position}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  const no = result.attempt.attemptNo

  return (
    <>
      <nav aria-label="Đường dẫn" className="mb-6">
        <ol className="flex flex-wrap items-center gap-2 text-[13px] leading-5 text-muted-foreground [&_a]:rounded-sm [&_a]:outline-none [&_a]:hover:text-foreground [&_a]:focus-visible:ring-3 [&_a]:focus-visible:ring-ring/50">
          <li className="flex items-center gap-2">
            <Link to="/exams">Kỳ thi</Link>
            <ChevronRight aria-hidden className="size-3.5" />
          </li>
          <li className="flex min-w-0 items-center gap-2">
            <Link to="/exams/$examId" params={{ examId }} className="wrap-anywhere">
              {result.examTitle}
            </Link>
            <ChevronRight aria-hidden className="size-3.5 shrink-0" />
          </li>
          <li aria-current="page" className="text-foreground">
            Lượt {no}
          </li>
        </ol>
      </nav>
      <PageHeader
        title={result.examTitle}
        description={`Kỳ thi · Lượt ${no} · ${shown ? 'Xem lại bài làm' : 'Kết quả'}`}
      />
      {submitted ? <SubmittedNotice why={submitted} /> : null}
      <div
        className={
          shown
            ? 'grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_320px]'
            : 'max-w-[880px]'
        }
      >
        <div className="flex min-w-0 flex-col gap-6">
          <InfoTable rows={infoRows(result)} />
          <Note result={result} />
          {shown ? (
            <section className="flex flex-col gap-4">
              <SectionTitle>Bài làm của bạn</SectionTitle>
              {questions.map((q) => (
                <ReviewCard key={q.position} item={q} />
              ))}
            </section>
          ) : null}
        </div>
        {shown ? (
          <div className="lg:sticky lg:top-6 max-lg:-order-1">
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
                  to="/exams/$examId"
                  params={{ examId }}
                  className="self-start rounded text-sm leading-[21px] font-semibold text-primary-700 outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
                >
                  Hoàn thành xem lại
                </Link>
              }
            />
          </div>
        ) : null}
      </div>
    </>
  )
}

const SUBMITTED: Record<ExamSubmitted, string> = {
  LEARNER: 'Bạn đã nộp bài.',
  TIME: 'Đã hết giờ làm bài. Bài làm đã được tự động nộp với các câu trả lời đã lưu.',
  CLOSED: 'Lượt làm đã kết thúc. Bài làm đã được nộp với các câu trả lời đã lưu.',
}

function SubmittedNotice({ why }: { why: ExamSubmitted }) {
  return (
    <Alert className="mb-6 rounded-xl border-success/30 bg-success-subtle px-3.5 py-3 text-text-secondary *:[svg]:text-success">
      <CircleCheck />
      <AlertDescription className="text-sm leading-[21px] text-text-secondary">
        {SUBMITTED[why]}
      </AlertDescription>
    </Alert>
  )
}

function outOf(score: number, max: number) {
  return `${formatPoints(score)} / ${formatPoints(max)}`
}

function infoRows(result: ExamAttemptResult): [string, ReactNode][] {
  const a = result.attempt
  const end = a.submittedAt ?? a.startedAt
  let score: ReactNode
  if (a.status === 'PENDING_GRADING') score = 'Chờ chấm'
  else if (a.score === null || a.maxScore === null) score = 'Đã nộp, chờ công bố'
  else score = outOf(a.score, a.maxScore)
  return [
    ['Bắt đầu lúc', formatDateTime(a.startedAt)],
    ['Trạng thái', a.autoSubmitted ? 'Tự nộp khi hết giờ' : 'Đã nộp'],
    ['Hoàn thành lúc', formatDateTime(end)],
    ['Thời gian làm', formatSpent(a.startedAt, end)],
    ['Điểm', score],
    ['Lượt đã dùng', `${result.attemptsUsed} / ${result.maxAttempts}`],
  ]
}

/**
 * One line: why there is no score yet (UC-12 2a, 2b), else why the questions are not shown
 * (3a). While the score waits, that is all the learner needs to know.
 */
function Note({ result }: { result: ExamAttemptResult }) {
  const text = noteText(result)
  if (!text) return null
  return (
    <p className="rounded-lg bg-subtle px-3 py-2.5 text-[13px] leading-5 text-text-secondary">
      {text}
    </p>
  )
}

function noteText(result: ExamAttemptResult): string | null {
  if (result.attempt.status === 'PENDING_GRADING') {
    return 'Bài làm có câu tự luận đang chờ giảng viên chấm. Điểm sẽ hiện khi chấm xong.'
  }
  if (!result.resultsPublished) {
    return 'Bài làm đã được ghi nhận. Điểm sẽ hiện khi giảng viên công bố.'
  }
  switch (result.reviewBlockedReason) {
    case 'NEVER':
      return 'Giảng viên không cho xem lại bài làm của kỳ thi này. Bạn chỉ xem được điểm.'
    case 'NOT_CLOSED':
      return result.reviewAvailableAt
        ? `Bạn xem lại được bài làm từ ${formatTimeDate(result.reviewAvailableAt)}, khi kỳ thi đóng.`
        : 'Bạn xem lại được bài làm sau khi kỳ thi đóng.'
    case 'IN_PROGRESS':
      return 'Bạn đang làm một bài thi. Phần xem lại sẽ hiện sau khi bạn nộp bài đó.'
    default:
      return null
  }
}

function BackToExam({ examId }: { examId: string }) {
  return (
    <Button asChild variant="outline" size="m" className="bg-surface">
      <Link to="/exams/$examId" params={{ examId }}>
        Về chi tiết kỳ thi
      </Link>
    </Button>
  )
}

/** Nothing during the first 300 ms, like the lists (5.10). */
function Skeleton() {
  return (
    <div
      role="status"
      aria-label="Đang tải kết quả"
      className="flex max-w-[880px] animate-in flex-col gap-6 delay-300 fill-mode-both fade-in-0"
    >
      <div className="h-5 w-64 animate-pulse rounded-md bg-subtle" />
      <div className="h-9 w-96 max-w-full animate-pulse rounded-md bg-subtle" />
      <div className="h-[300px] animate-pulse rounded-xl border bg-subtle" />
    </div>
  )
}
