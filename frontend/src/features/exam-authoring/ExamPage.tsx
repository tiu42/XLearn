import { useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import { CircleAlert, CircleCheck, ClipboardCheck } from 'lucide-react'

import { Breadcrumb } from '@/components/app/Breadcrumb'
import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { Pill } from '@/components/app/course/Pill'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { updatedLabel } from '@/features/authoring/format'
import { scheduleLabel } from '@/features/exam/format'
import { ApiError } from '@/lib/problem'

import { authoringExamQuery, type AuthoringExam, type LoadedExam } from './api'
import { examError, isConflict } from './errors'
import { ExamActions } from './ExamActions'
import { STATE_LABEL, STATE_TONE } from './format'

const BackToExams = () => <Link to="/teach/exams">Kỳ thi</Link>

export type ExamPageProps = LoadedExam & {
  /** Reads the exam again; what is typed is lost. */
  reload: () => void
  notice: string | null
  setNotice: (notice: string | null) => void
}

/** Every page of an exam: reads it, then draws the page, started again on each new version. */
export function ExamPage({
  examId,
  children,
}: {
  examId: string
  children: (props: ExamPageProps) => ReactNode
}) {
  const query = useQuery(authoringExamQuery(examId))
  const [notice, setNotice] = useState<string | null>(null)
  if (query.data) {
    return children({
      ...query.data,
      reload: () => void query.refetch(),
      notice,
      setNotice,
    })
  }
  if (!query.isError) return <ExamSkeleton />
  const missing = query.error instanceof ApiError && [400, 404].includes(query.error.status)
  return missing ? (
    <EmptyState
      icon={<ClipboardCheck />}
      title="Không tìm thấy kỳ thi"
      description="Kỳ thi không tồn tại, đã bị xóa hoặc bạn không phụ trách kỳ thi này."
      action={
        <Button asChild size="m">
          <Link to="/teach/exams">Về danh sách kỳ thi</Link>
        </Button>
      }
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

export function ExamSkeleton() {
  return (
    <div
      role="status"
      aria-label="Đang tải kỳ thi"
      className="grid animate-in gap-5 delay-300 fill-mode-both fade-in-0 xl:grid-cols-[minmax(0,1fr)_360px]"
    >
      <div className="h-[560px] animate-pulse rounded-2xl border bg-subtle" />
      <div className="h-80 animate-pulse rounded-2xl border bg-subtle" />
    </div>
  )
}

const TAB =
  'flex h-9 items-center gap-2 rounded-[9px] px-3.5 text-sm font-medium text-text-secondary outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 aria-[current=page]:bg-surface aria-[current=page]:font-semibold aria-[current=page]:text-foreground aria-[current=page]:shadow-sm'

function Count({ children }: { children: number }) {
  return <span className="text-xs font-medium text-muted-foreground">{children}</span>
}

function ExamTabs({ exam }: { exam: AuthoringExam }) {
  const params = { examId: exam.id }
  return (
    <nav
      aria-label="Các trang của kỳ thi"
      className="mb-5 flex w-fit flex-wrap gap-1 rounded-xl bg-subtle p-1"
    >
      <Link
        to="/teach/exams/$examId"
        params={params}
        activeOptions={{ exact: true }}
        className={TAB}
      >
        Cấu hình
      </Link>
      <Link to="/teach/exams/$examId/questions" params={params} className={TAB}>
        Câu hỏi
        <Count>{exam.questionCount}</Count>
      </Link>
      <Link to="/teach/exams/$examId/bank" params={params} className={TAB}>
        Ngân hàng câu hỏi
      </Link>
      <Link to="/teach/exams/$examId/candidates" params={params} className={TAB}>
        Thí sinh
        <Count>{exam.candidateCount}</Count>
      </Link>
      {exam.state === 'DRAFT' ? null : (
        <Link to="/teach/exams/$examId/attempts" params={params} className={TAB}>
          Bài làm & chấm
          <Count>{exam.attemptCount}</Count>
        </Link>
      )}
    </nav>
  )
}

/** When it opens or closes, unless the state already says as much. */
function scheduleOf(exam: AuthoringExam): string | null {
  const { state } = exam
  if (state === 'DRAFT' || state === 'ARCHIVED') return null
  const label = scheduleLabel({ ...exam, state })
  return label === STATE_LABEL[state] ? null : label
}

/** The same on every page of an exam (Figma 349:19166); `children` are the page's own buttons. */
export function ExamHeader({
  exam,
  notice,
  setNotice,
  isDirty = false,
  children,
}: Pick<ExamPageProps, 'exam' | 'notice' | 'setNotice'> & {
  isDirty?: boolean
  children?: ReactNode
}) {
  const navigate = useNavigate()
  return (
    <>
      <Breadcrumb parent={<BackToExams />} current={exam.title} />
      <div className="flex flex-wrap items-start justify-between gap-x-4">
        <PageHeader
          title={exam.title}
          description={
            <span className="mt-2 flex flex-wrap items-center gap-2.5 text-[13px]">
              <Pill tone={STATE_TONE[exam.state]}>{STATE_LABEL[exam.state]}</Pill>
              {[
                exam.course ? `${exam.course.code} · ${exam.course.title}` : 'Kỳ thi độc lập',
                scheduleOf(exam),
                `Cập nhật ${updatedLabel(exam.updatedAt)}`,
              ]
                .filter(Boolean)
                .join(' · ')}
            </span>
          }
        />
        <div className="mb-6 flex flex-wrap items-center gap-3">
          <p role="status" className="flex items-center gap-1.5 text-[13px] text-success">
            {notice && !isDirty ? (
              <>
                <CircleCheck aria-hidden className="size-4" />
                {notice}
              </>
            ) : null}
          </p>
          {/* Publishing, opening, closing and scores are the owner's (22/12/2026). */}
          {exam.myRole === 'OWNER' ? (
            <ExamActions
              exam={exam}
              hasUnsavedChanges={isDirty}
              onDone={setNotice}
              onDeleted={() => void navigate({ to: '/teach/exams', replace: true })}
            />
          ) : null}
          {children}
        </div>
      </div>
      <ExamTabs exam={exam} />
    </>
  )
}

/** What only the owner of the exam changes (22/12/2026). */
export function OwnerOnlyNotice({ what }: { what: string }) {
  return (
    <Alert variant="warning" role="note" className="mb-5">
      <CircleAlert />
      <AlertDescription className="text-[13px] leading-5">
        {what} do quản lý đào tạo phụ trách kỳ thi thay đổi. Bạn soạn đề và chấm bài.
      </AlertDescription>
    </Alert>
  )
}

/** Nothing here can change any more, and why. */
export function LockedNotice({ exam }: { exam: AuthoringExam }) {
  const text =
    exam.state === 'ARCHIVED'
      ? 'Kỳ thi đang lưu trữ. Khôi phục kỳ thi để sửa.'
      : exam.attemptCount > 0
        ? `Kỳ thi đã có ${exam.attemptCount} lượt làm. Chỉ sửa được giờ mở, giờ đóng, cách công bố và xem lại, để mọi thí sinh thi cùng một đề.`
        : null
  return text ? (
    <Alert variant="warning" role="note" className="mb-5">
      <CircleAlert />
      <AlertDescription className="text-[13px] leading-5">{text}</AlertDescription>
    </Alert>
  ) : null
}

export function ConflictNotice({ error, reload }: { error: unknown; reload: () => void }) {
  if (!isConflict(error)) return null
  return (
    <Alert variant="warning" className="mb-5">
      <CircleAlert />
      <AlertDescription className="flex flex-wrap items-center gap-x-4 gap-y-2 text-[13px] leading-5">
        {examError(error)}
        <Button type="button" variant="outline" size="s" className="bg-surface" onClick={reload}>
          Tải bản mới nhất
        </Button>
      </AlertDescription>
    </Alert>
  )
}
