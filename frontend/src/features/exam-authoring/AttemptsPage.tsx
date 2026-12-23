import { useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { CircleAlert, ClipboardCheck } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { Pagination } from '@/components/app/Pagination'
import { Person } from '@/components/app/Person'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { StatCards } from '@/components/app/StatCards'
import { Pill } from '@/components/app/course/Pill'
import { SearchBox } from '@/components/app/course/Toolbar'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { formatPoints, formatTimeDay } from '@/features/exam/format'
import { useCursorPager } from '@/lib/use-cursor-pager'
import { cn } from '@/lib/utils'

import {
  examCandidatesQuery,
  type AuthoringExam,
  type CandidateState,
  type ExamCandidateRow,
} from './api'
import { ExamHeader, ExamPage, type ExamPageProps } from './ExamPage'
import { CANDIDATE_LABEL, CANDIDATE_TONE, percent } from './format'
import { OverrideDialog } from './OverrideDialog'
import { RegradeNotice } from './RegradeNotice'
import type { CandidatesSearch } from './search'

const PAGE_SIZE = 20

const TABS: {
  state: CandidateState | undefined
  label: string
  count: 'all' | 'pendingGrading' | 'inProgress' | 'graded' | 'notStarted'
}[] = [
  { state: undefined, label: 'Tất cả', count: 'all' },
  { state: 'PENDING_GRADING', label: CANDIDATE_LABEL.PENDING_GRADING, count: 'pendingGrading' },
  { state: 'IN_PROGRESS', label: CANDIDATE_LABEL.IN_PROGRESS, count: 'inProgress' },
  { state: 'GRADED', label: CANDIDATE_LABEL.GRADED, count: 'graded' },
  { state: 'NOT_STARTED', label: CANDIDATE_LABEL.NOT_STARTED, count: 'notStarted' },
]

type Props = {
  examId: string
  search: CandidatesSearch
  onSearchChange: (patch: Partial<CandidatesSearch>) => void
}

/** SCR-I12, tab "Bài làm & chấm" (UC-20 steps 5 and 6). Figma 350:18897. */
export function AttemptsPage({ examId, ...props }: Props) {
  return <ExamPage examId={examId}>{(page) => <Attempts {...page} {...props} />}</ExamPage>
}

function Attempts({
  exam,
  notice,
  setNotice,
  search,
  onSearchChange,
}: ExamPageProps & Omit<Props, 'examId'>) {
  const pager = useCursorPager(JSON.stringify(search))
  const query = useQuery(
    examCandidatesQuery(exam.id, {
      q: search.q,
      state: search.state,
      limit: PAGE_SIZE,
      cursor: pager.cursor,
    }),
  )
  const [changing, setChanging] = useState<ExamCandidateRow | null>(null)
  const { data } = query
  const nextCursor = data?.page.nextCursor

  return (
    <>
      <ExamHeader exam={exam} notice={notice} setNotice={setNotice} />
      <StatCards
        cards={[
          {
            label: 'Đã nộp',
            value: data?.stats.submittedCount,
            caption: `Trên ${data?.counts.all ?? 0} thí sinh`,
          },
          { label: 'Chờ chấm', value: data?.stats.pendingAnswerCount, caption: 'Câu tự luận' },
          {
            label: 'Điểm trung bình',
            value: data ? shown(data.stats.averagePct) : undefined,
            caption: 'Của người đã chấm xong',
          },
          {
            label: 'Tỉ lệ đạt',
            value: data ? shown(data.stats.passedPct) : undefined,
            caption: `Đạt từ ${percent(exam.passScorePct)}`,
          },
        ]}
      />
      <RegradeNotice examId={exam.id} />
      {data?.firstPendingAttemptId ? (
        <Alert variant="warning" role="note" className="mb-5">
          <CircleAlert />
          <AlertDescription className="flex flex-wrap items-center gap-x-4 gap-y-2 text-[13px] leading-5">
            Còn {data.stats.pendingAnswerCount} câu tự luận chờ chấm. Chấm hết mới công bố điểm
            được.
            <Button asChild size="s" className="no-underline!">
              <Link
                to="/teach/exams/$examId/attempts/$attemptId"
                params={{ examId: exam.id, attemptId: data.firstPendingAttemptId }}
              >
                Chấm {data.stats.pendingAnswerCount} câu
              </Link>
            </Button>
          </AlertDescription>
        </Alert>
      ) : null}
      <section aria-label="Bài làm" className="overflow-hidden rounded-2xl border bg-card">
        <div className="flex flex-wrap items-center gap-3 px-5 py-4">
          <SearchBox
            value={search.q ?? ''}
            placeholder="Tìm theo tên, email…"
            onChange={(q) => onSearchChange({ q: q || undefined })}
          />
          <SegmentedControl
            label="Trạng thái bài làm"
            options={TABS.map((tab) => ({
              value: tab.state,
              label: tab.label,
              content: (
                <>
                  {tab.label}
                  <span className="text-xs font-medium text-muted-foreground">
                    {data?.counts[tab.count]}
                  </span>
                </>
              ),
            }))}
            value={search.state}
            onChange={(state) => onSearchChange({ state })}
            itemClassName="gap-2 px-3 text-sm font-medium aria-pressed:font-semibold"
          />
        </div>
        {query.isError && !data ? (
          <div className="border-t p-5">
            <EmptyState
              icon={<ClipboardCheck />}
              title="Không tải được bài làm"
              description="Kiểm tra kết nối mạng rồi thử lại."
              action={
                <Button size="m" onClick={() => void query.refetch()}>
                  Thử lại
                </Button>
              }
            />
          </div>
        ) : !data ? (
          <div role="status" aria-label="Đang tải bài làm" className="border-t p-5">
            <div className="h-72 animate-pulse rounded-xl bg-subtle" />
          </div>
        ) : data.items.length === 0 && pager.page === 1 ? (
          <p role="status" className="border-t px-5 py-14 text-center text-sm text-muted-foreground">
            Không có thí sinh phù hợp.
          </p>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table
                aria-busy={query.isPlaceholderData}
                className={cn(
                  'w-full min-w-[940px]',
                  query.isPlaceholderData && 'opacity-60 transition-opacity',
                )}
              >
                <thead className="bg-subtle">
                  <tr>
                    <th className={HEAD}>Thí sinh</th>
                    <th className={cn(HEAD, 'w-[90px]')}>Lượt</th>
                    <th className={cn(HEAD, 'w-[160px]')}>Nộp lúc</th>
                    <th className={cn(HEAD, 'w-[120px]')}>Điểm</th>
                    <th className={cn(HEAD, 'w-[120px]')}>Trạng thái</th>
                    <th className={cn(HEAD, 'w-[230px]')}>
                      <span className="sr-only">Thao tác</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((row) => (
                    <Row key={row.user.id} exam={exam} row={row} onChange={setChanging} />
                  ))}
                </tbody>
              </table>
            </div>
            <div className="border-t px-5 pb-4 [&>nav]:mt-0 [&>nav]:border-t-0">
              <Pagination
                page={pager.page}
                pageSize={PAGE_SIZE}
                shown={data.items.length}
                totalCount={data.totalCount}
                unit="thí sinh"
                busy={query.isPlaceholderData}
                onPrevious={pager.page > 1 ? pager.previous : undefined}
                onNext={nextCursor ? () => pager.next(nextCursor) : undefined}
              />
            </div>
          </>
        )}
      </section>
      {changing ? (
        <OverrideDialog
          exam={exam}
          candidate={changing}
          onClose={() => setChanging(null)}
          onSaved={() => {
            setChanging(null)
            setNotice(`Đã lưu quyền riêng của ${changing.user.fullName}.`)
          }}
        />
      ) : null}
    </>
  )
}

const HEAD = 'px-3 py-2.5 text-left text-xs font-medium text-muted-foreground first:pl-5 last:pr-5'
const CELL = 'px-3 py-3 align-middle text-sm first:pl-5 last:pr-5'

const shown = (pct: number | null) => (pct === null ? '—' : percent(pct))

const Caption = ({ children }: { children: ReactNode }) => (
  <span className="block text-xs leading-[18px] text-muted-foreground">{children}</span>
)

function Row({
  exam,
  row,
  onChange,
}: {
  exam: AuthoringExam
  row: ExamCandidateRow
  onChange: (row: ExamCandidateRow) => void
}) {
  const submitted = row.attempts.filter((attempt) => attempt.submittedAt)
  const last = submitted.reduce<(typeof submitted)[number] | undefined>(
    (latest, attempt) => (!latest || attempt.attemptNo > latest.attemptNo ? attempt : latest),
    undefined,
  )
  const extra = [
    row.extraAttempts ? `+${row.extraAttempts} lượt` : null,
    row.extraMinutes ? `+${row.extraMinutes} phút` : null,
  ].filter(Boolean)
  return (
    <tr className="border-t">
      <td className={CELL}>
        <Person name={row.user.fullName}>
          {[row.user.email, row.user.departmentName].filter(Boolean).join(' · ')}
        </Person>
      </td>
      <td className={CELL}>
        {row.attempts.length}/{row.maxAttempts}
        {extra.length ? <Caption>{extra.join(', ')}</Caption> : null}
      </td>
      <td className={cn(CELL, 'text-[13px] text-text-secondary')}>
        {last?.submittedAt ? formatTimeDay(last.submittedAt) : '—'}
        {last?.autoSubmitted ? <Caption>Tự nộp khi hết giờ</Caption> : null}
      </td>
      <td className={CELL}>
        {row.score === null || row.maxScore === null ? (
          '—'
        ) : (
          <>
            <span className="font-semibold">
              {formatPoints(row.score)}/{formatPoints(row.maxScore)}
            </span>
            {row.passed === null ? null : <Caption>{row.passed ? 'Đạt' : 'Chưa đạt'}</Caption>}
          </>
        )}
      </td>
      <td className={CELL}>
        <Pill tone={CANDIDATE_TONE[row.state]}>{CANDIDATE_LABEL[row.state]}</Pill>
      </td>
      <td className={cn(CELL, 'text-right')}>
        <div className="flex flex-wrap justify-end gap-1.5">
          {[...submitted]
            .sort((a, b) => a.attemptNo - b.attemptNo)
            .map((attempt) => {
              const waiting = attempt.status === 'PENDING_GRADING'
              const label = waiting ? 'Chấm' : 'Xem'
              return (
                <Button
                  key={attempt.id}
                  asChild
                  variant={waiting ? 'default' : 'outline'}
                  size="s"
                  className={waiting ? undefined : 'border-input bg-surface'}
                >
                  <Link
                    to="/teach/exams/$examId/attempts/$attemptId"
                    params={{ examId: exam.id, attemptId: attempt.id }}
                    aria-label={`${label} lượt ${attempt.attemptNo} của ${row.user.fullName}`}
                  >
                    {submitted.length > 1 ? `${label} lượt ${attempt.attemptNo}` : label}
                  </Link>
                </Button>
              )
            })}
          {exam.state === 'ARCHIVED' || exam.myRole !== 'OWNER' ? null : (
            <Button
              variant="ghost"
              size="s"
              aria-label={`Cấp thêm lượt hoặc thời gian cho ${row.user.fullName}`}
              onClick={() => onChange(row)}
            >
              Cấp thêm
            </Button>
          )}
        </div>
      </td>
    </tr>
  )
}
