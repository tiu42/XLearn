import { useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import { CircleAlert, CircleCheck, ClipboardCheck } from 'lucide-react'

import { Breadcrumb } from '@/components/app/Breadcrumb'
import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { PAGE_TAB, PageTabs, SavedNotice } from '@/components/app/PageTabs'
import { Pill } from '@/components/app/course/Pill'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { ApiError } from '@/lib/problem'

import { authoringExamQuery, type AuthoringExam, type LoadedExam } from './api'
import { examError, isConflict } from './errors'
import { ExamMenu, PublishResultsButton } from './ExamActions'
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

function Count({ children }: { children: number }) {
  return <span className="text-xs font-medium text-muted-foreground">{children}</span>
}

function ExamTabs({ exam, actions }: { exam: AuthoringExam; actions: ReactNode }) {
  const params = { examId: exam.id }
  return (
    <PageTabs label="Các trang của kỳ thi" actions={actions}>
      <Link
        to="/teach/exams/$examId"
        params={params}
        activeOptions={{ exact: true }}
        className={PAGE_TAB}
      >
        Cấu hình
      </Link>
      <Link to="/teach/exams/$examId/questions" params={params} className={PAGE_TAB}>
        Câu hỏi
        <Count>{exam.questionCount}</Count>
      </Link>
      <Link to="/teach/exams/$examId/bank" params={params} className={PAGE_TAB}>
        Ngân hàng câu hỏi
      </Link>
      <Link to="/teach/exams/$examId/candidates" params={params} className={PAGE_TAB}>
        Thí sinh
        <Count>{exam.candidateCount}</Count>
      </Link>
      {exam.state === 'DRAFT' ? null : (
        <Link to="/teach/exams/$examId/attempts" params={params} className={PAGE_TAB}>
          Bài làm & chấm
          <Count>{exam.attemptCount}</Count>
        </Link>
      )}
    </PageTabs>
  )
}

/** The same on every page of an exam, laid out like CourseHeader; `children` are the page's own
 * buttons, beside the tabs. */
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
  /** Publishing, opening, closing and scores are the owner's (22/12/2026). */
  const owner = exam.myRole === 'OWNER'
  return (
    <>
      <Breadcrumb parent={<BackToExams />} current={exam.title} />
      <div className="flex items-start gap-4">
        <div className="flex min-w-0 flex-1 flex-wrap items-start justify-between gap-x-4">
          <PageHeader
            title={exam.title}
            tag={<Pill tone={STATE_TONE[exam.state]}>{STATE_LABEL[exam.state]}</Pill>}
          />
          <SavedNotice icon={<CircleCheck aria-hidden className="size-4" />}>
            {isDirty ? null : notice}
          </SavedNotice>
        </div>
        {owner ? (
          <ExamMenu
            exam={exam}
            hasUnsavedChanges={isDirty}
            onDone={setNotice}
            onDeleted={() => void navigate({ to: '/teach/exams', replace: true })}
          />
        ) : null}
      </div>
      <ExamTabs
        exam={exam}
        actions={
          <>
            {owner ? (
              <PublishResultsButton exam={exam} hasUnsavedChanges={isDirty} onDone={setNotice} />
            ) : null}
            {children}
          </>
        }
      />
    </>
  )
}

/** What only the owner of the exam changes (22/12/2026). */
export function OwnerOnlyNotice({ exam, what }: { exam: AuthoringExam; what: string }) {
  return (
    <Alert
      variant="warning"
      role="note"
      className="mb-5"
      dismissKey={`exam-owner-only:${exam.id}:${what}`}
    >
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
        ? `Kỳ thi đã có ${exam.attemptCount} lượt làm. Chỉ sửa được ảnh bìa, giờ mở, giờ đóng, cách công bố và xem lại, để mọi thí sinh thi cùng một đề.`
        : null
  return text ? (
    <Alert
      variant="warning"
      role="note"
      className="mb-5"
      dismissKey={`exam-locked:${exam.id}:${exam.state === 'ARCHIVED'}`}
    >
      <CircleAlert />
      <AlertDescription className="text-[13px] leading-5">{text}</AlertDescription>
    </Alert>
  ) : null
}

export function ConflictNotice({ error, reload }: { error: unknown; reload: () => void }) {
  if (!isConflict(error)) return null
  return (
    <Alert variant="warning" className="mb-5" dismissible>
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
