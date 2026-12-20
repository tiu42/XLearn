import { useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useLocation } from '@tanstack/react-router'
import { CircleCheck, ClipboardCheck } from 'lucide-react'

import { Breadcrumb } from '@/components/app/Breadcrumb'
import { Pill } from '@/components/app/course/Pill'
import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { useCountdown } from '@/features/question/use-countdown'
import { ApiError } from '@/lib/problem'
import { cn } from '@/lib/utils'

import { examDetailQuery, sebRequiredTitle, type ExamLearnerView, type MyExamAttempt } from './api'
import { formatHms, formatPoints, formatTimeDay, formatTimeLeft } from './format'
import type { ExamSubmitted } from './history'
import { SebRequired } from './SebRequired'
import { StartExamDialog } from './StartExamDialog'

/**
 * SCR-L20 Chi tiết kỳ thi (UC-10). Figma 365:21787, 365:21947, 365:22106, 365:22265 and
 * 365:22425 (outside Safe Exam Browser). No AI on exam screens.
 */
export function ExamDetailPage({ examId }: { examId: string }) {
  const query = useQuery(examDetailQuery(examId))
  const exam = query.data
  // Set by the attempt page when it hands over (UC-11 step 5, 4a).
  const submitted = useLocation({ select: (location) => location.state.examSubmitted })

  if (!exam) {
    if (!query.isError) return <Skeleton />
    const sebTitle = sebRequiredTitle(query.error)
    if (sebTitle !== null) return <SebRequired title={sebTitle} />
    return query.error instanceof ApiError && query.error.status === 404 ? (
      <EmptyState
        icon={<ClipboardCheck />}
        title="Không tìm thấy kỳ thi"
        description="Kỳ thi không tồn tại hoặc không được giao cho bạn."
        action={<BackToExams />}
      />
    ) : (
      <EmptyState
        icon={<ClipboardCheck />}
        title="Không tải được kỳ thi"
        description="Kiểm tra kết nối mạng rồi thử lại."
        action={
          <Button size="m" onClick={() => void query.refetch()}>
            Thử lại
          </Button>
        }
      />
    )
  }

  return (
    <>
      <Breadcrumb parent={<Link to="/exams">Kỳ thi</Link>} current={exam.title} />
      <PageHeader
        title={exam.title}
        description={exam.courseTitle ? `Khóa “${exam.courseTitle}”` : undefined}
      />
      {exam.description ? (
        <p className="-mt-2 mb-6 max-w-[720px] text-sm leading-[21px] whitespace-pre-line text-text-secondary">
          {exam.description}
        </p>
      ) : null}
      {submitted ? <SubmittedNotice why={submitted} /> : null}
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
        <Rules exam={exam} />
        <div className="flex flex-col gap-4">
          <StartCard
            exam={exam}
            receivedAt={query.dataUpdatedAt}
            onBoundary={() => void query.refetch()}
          />
          <AttemptsCard exam={exam} />
        </div>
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

function Card({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <section className={cn('flex flex-col rounded-2xl border bg-card p-5', className)}>
      {children}
    </section>
  )
}

/** Left card "Quy chế kỳ thi" (UC-10 step 2), trimmed to four rows (20/12/2026). */
function Rules({ exam }: { exam: ExamLearnerView }) {
  const rows: [string, string][] = [
    ['Mở lúc', exam.openAt ? formatTimeDay(exam.openAt) : 'Chưa có lịch'],
    ['Thời lượng', formatHms(exam.durationMinutes)],
    ['Số câu', String(exam.questionCount)],
    ['Số lượt làm', String(exam.maxAttempts)],
  ]
  return (
    <Card>
      <h2 className="pb-3 text-base leading-6 font-semibold">Quy chế kỳ thi</h2>
      <dl>
        {rows.map(([label, value]) => (
          <div key={label} className="flex items-start gap-2 border-t py-2.5 text-sm leading-[21px]">
            <dt className="text-muted-foreground">{label}</dt>
            <dd className="ml-auto text-right font-semibold">{value}</dd>
          </div>
        ))}
      </dl>
      <div className="flex flex-col gap-1.5 rounded-xl bg-subtle px-3.5 py-3">
        <p className="text-sm leading-[21px] font-semibold">Lưu ý khi làm bài</p>
        <ul className="flex flex-col gap-1.5 text-[13px] leading-5 text-text-secondary">
          <li>• Bài làm tự lưu; mất mạng vẫn có thể tiếp tục trong thời gian còn lại.</li>
          <li>• Hết giờ bài làm tự nộp.</li>
          <li>• Trợ lý AI không dùng được trong kỳ thi.</li>
        </ul>
      </div>
    </Card>
  )
}

/** Right card "Trạng thái": the way in, or why not (UC-10 step 3, 3a). */
function StartCard({
  exam,
  receivedAt,
  onBoundary,
}: {
  exam: ExamLearnerView
  receivedAt: number
  /** The exam opens or closes now: ask the server again. */
  onBoundary: () => void
}) {
  // The next opening or closing time, counted on the server's clock.
  const boundary =
    exam.state === 'UPCOMING' ? exam.openAt : exam.state === 'ONGOING' ? exam.closeAt : null
  const remaining = useCountdown(boundary, exam.serverNow, receivedAt, onBoundary)
  const [confirming, setConfirming] = useState(false)
  const { action, reason } = exam.start

  let tag: ReactNode
  let note: string
  if (reason === 'CLOSED') {
    tag = <Pill>Đã đóng</Pill>
    note = exam.closeAt ? `Kỳ thi đã đóng lúc ${formatTimeDay(exam.closeAt)}.` : 'Kỳ thi đã đóng.'
  } else if (reason === 'NOT_OPEN') {
    tag = <Pill>Chưa mở</Pill>
    note = exam.openAt
      ? `Kỳ thi mở lúc ${formatTimeDay(exam.openAt)}.`
      : 'Kỳ thi chưa có lịch mở. Giảng viên sẽ mở kỳ thi khi tới giờ.'
  } else if (reason === 'NO_ATTEMPTS_LEFT') {
    tag = <Pill tone="warning">Hết lượt</Pill>
    note = `Bạn đã dùng hết ${exam.maxAttempts} lượt làm bài.`
  } else {
    tag = <Pill tone="success">Đang mở</Pill>
    const closing =
      remaining !== null
        ? `Còn ${formatTimeLeft(remaining)} trước khi đóng.`
        : 'Kỳ thi mở tới khi giảng viên đóng.'
    note = action === 'RESUME' ? `Bạn đang có một lượt làm dở. ${closing}` : closing
  }

  return (
    <Card className="gap-3.5">
      <div className="flex items-center gap-2">
        <h2 className="text-sm leading-[21px] font-semibold">Trạng thái</h2>
        <span className="ml-auto">{tag}</span>
      </div>
      <p className="text-[13px] leading-5 text-text-secondary" aria-live="polite">
        {note}
      </p>
      {action === 'BLOCKED' ? (
        <Button size="m" variant="outline" disabled className="w-full">
          Không thể bắt đầu
        </Button>
      ) : (
        <>
          {action === 'RESUME' && exam.activeAttemptId ? (
            // Back to the attempt in progress (UC-11 4b): the clock never stopped.
            <Button asChild size="m" className="w-full">
              <Link
                to="/exams/$examId/attempts/$attemptId"
                params={{ examId: exam.id, attemptId: exam.activeAttemptId }}
              >
                Tiếp tục làm bài
              </Link>
            </Button>
          ) : (
            <>
              <Button size="m" className="w-full" onClick={() => setConfirming(true)}>
                Bắt đầu làm bài
              </Button>
              <StartExamDialog exam={exam} open={confirming} onOpenChange={setConfirming} />
            </>
          )}
          {exam.requireSeb ? (
            <p className="text-[13px] leading-5 text-muted-foreground">
              Trang này phải được mở trong Safe Exam Browser.
            </p>
          ) : null}
        </>
      )}
    </Card>
  )
}

function attemptLine(attempt: MyExamAttempt): string {
  const no = `Lượt ${attempt.attemptNo}`
  if (attempt.status === 'IN_PROGRESS') return `${no} · Đang làm`
  if (attempt.status === 'PENDING_GRADING') return `${no} · Chờ chấm`
  if (attempt.score === null || attempt.maxScore === null) return `${no} · Đã nộp, chờ công bố`
  const result = attempt.passed ? 'Đạt' : 'Không đạt'
  return `${no} · ${formatPoints(attempt.score)}/${formatPoints(attempt.maxScore)} · ${result}`
}

/** Right card "Kết quả các lượt trước"; the link to the results once one is in (UC-10 3c). */
function AttemptsCard({ exam }: { exam: ExamLearnerView }) {
  const submitted = exam.myAttempts.some((a) => a.status !== 'IN_PROGRESS')
  return (
    <Card className="gap-3.5">
      <h2 className="text-sm leading-[21px] font-semibold">Kết quả các lượt trước</h2>
      {exam.myAttempts.length ? (
        <ul className="flex flex-col gap-2 text-[13px] leading-5 text-text-secondary">
          {exam.myAttempts.map((attempt) => (
            <li key={attempt.id}>{attemptLine(attempt)}</li>
          ))}
        </ul>
      ) : (
        <p className="text-[13px] leading-5 text-muted-foreground">Chưa có lượt làm nào.</p>
      )}
      {submitted ? (
        <Button asChild size="s" variant="ghost" className="self-start">
          <Link to="/exams/$examId/results" params={{ examId: exam.id }}>
            Xem kết quả
          </Link>
        </Button>
      ) : null}
    </Card>
  )
}

function BackToExams() {
  return (
    <Button asChild variant="outline" size="m" className="bg-surface">
      <Link to="/exams">Về trang Kỳ thi</Link>
    </Button>
  )
}

/** Nothing during the first 300 ms, like the lists (5.10). */
function Skeleton() {
  return (
    <div
      role="status"
      aria-label="Đang tải kỳ thi"
      className="flex animate-in flex-col gap-6 delay-300 fill-mode-both fade-in-0"
    >
      <div className="h-5 w-64 animate-pulse rounded-md bg-subtle" />
      <div className="h-9 w-96 max-w-full animate-pulse rounded-md bg-subtle" />
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
        <div className="h-[380px] animate-pulse rounded-2xl border bg-subtle" />
        <div className="h-[200px] animate-pulse rounded-2xl border bg-subtle" />
      </div>
    </div>
  )
}
