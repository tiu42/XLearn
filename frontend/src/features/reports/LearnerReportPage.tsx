import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { ArrowLeft, FileText, ListChecks, Play, Presentation } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { StatCards } from '@/components/app/StatCards'
import { formatDay, vnDay } from '@/components/app/course/format'
import { Pill } from '@/components/app/course/Pill'
import { Button } from '@/components/ui/button'
import { CourseTabs } from '@/features/authoring/CourseTabs'
import { CertificateActions } from '@/features/certificate-admin/CertificateActions'
import { CertificateStatePill } from '@/features/certificate-admin/CertificateStatePill'
import { ApiError } from '@/lib/problem'
import { cn } from '@/lib/utils'

import { learnerReportQuery, type LearnerReport } from './api'
import { CourseGate } from './CourseGate'
import { decimal, pct } from './format'

type Line = LearnerReport['lessons'][number]
type ExamAttempt = LearnerReport['exams'][number]['attempts'][number]

const TYPE = {
  TEXT: { label: 'Văn bản', icon: FileText },
  VIDEO: { label: 'Video', icon: Play },
  SLIDES: { label: 'Slide', icon: Presentation },
  QUIZ: { label: 'Quiz', icon: ListChecks },
} as const

const CELL = 'px-5 py-3 align-middle'

function day(iso: string | null | undefined): string {
  return iso ? formatDay(vnDay(iso), true) : '—'
}

function points(score: number | null, max: number | null): string {
  return score === null ? 'chờ chấm' : `${decimal(score)}/${decimal(max ?? 0)}`
}

/** UC-21 step 4, Figma 351:20106 (no "Đổi hạn": the learners tab has it; no Excel). */
export function LearnerReportPage({ courseId, userId }: { courseId: string; userId: string }) {
  return (
    <CourseGate courseId={courseId}>
      {(course) => <Detail courseId={courseId} userId={userId} learnerCount={course.learnerCount} />}
    </CourseGate>
  )
}

function Detail({
  courseId,
  userId,
  learnerCount,
}: {
  courseId: string
  userId: string
  learnerCount: number
}) {
  const query = useQuery(learnerReportQuery(courseId, userId))
  const back = (
    <Button asChild variant="ghost" size="s" className="mb-3 -ml-2">
      <Link to="/teach/courses/$courseId/report" params={{ courseId }} search={{ tab: 'compliance' }}>
        <ArrowLeft aria-hidden />
        Báo cáo
      </Link>
    </Button>
  )
  if (query.isError) {
    const missing = query.error instanceof ApiError && query.error.status === 404
    return (
      <>
        {back}
        <EmptyState
          title={missing ? 'Người này không học khóa này' : 'Không tải được báo cáo'}
          description={
            missing ? 'Chọn một người học khác trong báo cáo.' : 'Kiểm tra kết nối mạng rồi thử lại.'
          }
        />
      </>
    )
  }
  const report = query.data
  if (!report) return <div className="h-96 animate-pulse rounded-2xl bg-subtle" aria-hidden />
  const { learner, enrollment } = report
  return (
    <>
      {back}
      <header className="mb-6">
        <h1 className="text-[28px] leading-9 font-semibold tracking-[-0.56px]">
          {learner.fullName}
        </h1>
        <p className="mt-1 text-[15px] leading-[22.5px] text-text-secondary">
          {[
            learner.departmentName,
            learner.email,
            `${enrollment.type === 'ASSIGNED' ? 'Chỉ định' : 'Tự đăng ký'} ngày ${day(enrollment.enrolledAt)}`,
            enrollment.dueDate ? `hạn ${formatDay(enrollment.dueDate, true)}` : null,
          ]
            .filter(Boolean)
            .join(' · ')}
        </p>
      </header>
      <CourseTabs courseId={courseId} learnerCount={learnerCount} />
      <StatCards cards={cards(report)} />
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,2.4fr)_minmax(0,1fr)]">
        <Lessons lines={report.lessons} />
        <div className="flex flex-col gap-5">
          <Exams exams={report.exams} />
          <Certificates certificates={report.certificates} />
        </div>
      </div>
    </>
  )
}

function cards(report: LearnerReport) {
  const { enrollment } = report
  const lastExam = report.exams
    .flatMap((exam) => exam.attempts)
    .filter((a) => a.status !== 'IN_PROGRESS')
    .at(-1)
  return [
    {
      label: 'Tiến độ',
      value: pct(enrollment.progressPct),
      caption: `${enrollment.requiredDone}/${enrollment.requiredTotal} bài bắt buộc`,
    },
    {
      label: 'Trạng thái',
      value:
        enrollment.status === 'REMOVED'
          ? 'Đã gỡ'
          : enrollment.status === 'COMPLETED'
            ? 'Hoàn thành'
            : enrollment.overdueDays
              ? 'Quá hạn'
              : 'Đang học',
      caption: enrollment.overdueDays
        ? `${enrollment.overdueDays} ngày`
        : enrollment.completedAt
          ? `Ngày ${day(enrollment.completedAt)}`
          : '',
    },
    {
      label: 'Điểm quiz',
      value: report.quizAverage === null ? '—' : `${decimal(report.quizAverage)} / 10`,
      caption: 'Lượt cao nhất mỗi quiz, trung bình',
    },
    {
      label: 'Kỳ thi',
      value: lastExam ? examState(lastExam) : '—',
      caption: lastExam ? `Lượt ${lastExam.attemptNo} · ${points(lastExam.score, lastExam.maxScore)}` : 'Chưa thi',
    },
  ]
}

function examState(attempt: ExamAttempt): string {
  if (attempt.status === 'PENDING_GRADING') return 'Chờ chấm'
  if (attempt.passed === null) return 'Đã nộp'
  return attempt.passed ? 'Đạt' : 'Chưa đạt'
}

function Lessons({ lines }: { lines: Line[] }) {
  return (
    <section className="overflow-hidden rounded-2xl border bg-card">
      <h2 className="px-5 pt-5 pb-3 text-base leading-6 font-semibold">Tiến độ từng bài</h2>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[640px] text-sm">
          <thead className="bg-subtle text-left text-[13px] text-muted-foreground">
            <tr>
              <th className={cn(CELL, 'py-2.5 font-medium')}>Bài học</th>
              <th className={cn(CELL, 'py-2.5 font-medium')}>Loại</th>
              <th className={cn(CELL, 'py-2.5 font-medium')}>Trạng thái</th>
              <th className={cn(CELL, 'py-2.5 font-medium')}>Kết quả</th>
              <th className={cn(CELL, 'py-2.5 font-medium')}>Gần nhất</th>
            </tr>
          </thead>
          <tbody>
            {lines.map((line) => {
              const Icon = TYPE[line.type].icon
              return (
                <tr key={line.lessonId} className="border-t">
                  <td className={cn(CELL, 'font-medium')}>
                    <span className="flex items-center gap-2">
                      <Icon aria-hidden className="size-4 shrink-0 text-muted-foreground" />
                      {line.title}
                      {line.isRequired ? null : (
                        <span className="text-xs font-normal text-muted-foreground">(tùy chọn)</span>
                      )}
                    </span>
                  </td>
                  <td className={CELL}>{TYPE[line.type].label}</td>
                  <td className={CELL}>
                    <Status line={line} />
                  </td>
                  <td className={cn(CELL, 'text-text-secondary')}>{result(line)}</td>
                  <td className={CELL}>{line.status === 'NOT_STARTED' ? '—' : day(line.lastAt)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}

function Status({ line }: { line: Line }) {
  if (line.status === 'COMPLETED') return <Pill tone="success">Hoàn thành</Pill>
  if (line.type === 'QUIZ' && line.quizAttempts.some((a) => a.status === 'SUBMITTED')) {
    return <Pill tone="warning">Chưa đạt</Pill>
  }
  if (line.status === 'IN_PROGRESS') return <Pill tone="warning">Đang học</Pill>
  return <Pill>Chưa bắt đầu</Pill>
}

function result(line: Line): string {
  if (line.quizAttempts.length > 0) {
    return line.quizAttempts
      .map((a) =>
        a.status === 'IN_PROGRESS'
          ? `Lượt ${a.attemptNo}: đang làm`
          : `Lượt ${a.attemptNo}: ${points(a.score, a.maxScore)}`,
      )
      .join(' · ')
  }
  if (line.checkpoints) {
    return `${line.checkpoints.correct}/${line.checkpoints.total} câu giữa video đúng`
  }
  return '—'
}

function Exams({ exams }: { exams: LearnerReport['exams'] }) {
  return (
    <section className="flex flex-col gap-4 rounded-2xl border bg-card p-5">
      <h2 className="text-base leading-6 font-semibold">Kỳ thi</h2>
      {exams.length === 0 ? (
        <p className="text-sm text-muted-foreground">Chưa thi kỳ thi nào của khóa.</p>
      ) : (
        exams.map((exam) => (
          <div key={exam.examId} className="flex flex-col gap-2">
            <h3 className="text-sm font-semibold">{exam.title}</h3>
            <ul className="flex flex-col gap-2">
              {exam.attempts.map((a) => (
                <li key={a.attemptId} className="flex items-center justify-between gap-3 text-[13px]">
                  <span className="text-text-secondary">
                    Lượt {a.attemptNo}
                    {a.submittedAt ? ` · nộp ${day(a.submittedAt)}` : ' · đang làm'}
                    {a.status === 'IN_PROGRESS' ? null : ` · ${points(a.score, a.maxScore)}`}
                    {a.status === 'IN_PROGRESS' ? null : ` · ${examState(a)}`}
                  </span>
                  {a.status === 'IN_PROGRESS' ? null : (
                    <Button asChild variant="outline" size="s" className="bg-surface">
                      <Link
                        to="/teach/exams/$examId/attempts/$attemptId"
                        params={{ examId: exam.examId, attemptId: a.attemptId }}
                      >
                        Xem bài làm
                      </Link>
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          </div>
        ))
      )}
    </section>
  )
}

/** Certificates of the course and its exams; the owner renews or revokes them. */
function Certificates({ certificates }: { certificates: LearnerReport['certificates'] }) {
  return (
    <section className="flex flex-col gap-4 rounded-2xl border bg-card p-5">
      <h2 className="text-base leading-6 font-semibold">Chứng chỉ</h2>
      {certificates.length === 0 ? (
        <p className="text-sm text-muted-foreground">Chưa có chứng chỉ nào của khóa.</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {certificates.map((c) => (
            <li key={c.id} className="flex items-start gap-3">
              <div className="flex min-w-0 flex-1 flex-col gap-1">
                <span className="text-sm font-semibold break-words">
                  {c.fromExam ? 'Kỳ thi: ' : ''}
                  {c.title}
                </span>
                <span className="flex flex-wrap items-center gap-2 text-[13px] text-text-secondary">
                  <CertificateStatePill state={c.state} />
                  Cấp {day(c.issuedAt)} · {c.expiresAt ? `hết hạn ${day(c.expiresAt)}` : 'không thời hạn'}
                </span>
                {c.revokedReason ? (
                  <span className="text-[13px] text-muted-foreground">
                    Lý do thu hồi: {c.revokedReason}
                  </span>
                ) : null}
              </div>
              {c.canManage ? (
                <CertificateActions
                  certificate={{ id: c.id, title: c.title, expiresAt: c.expiresAt }}
                />
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
