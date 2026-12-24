import type { ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { CircleAlert, ClipboardCheck } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { FramePage, ListFrame, STICKY_HEAD } from '@/components/app/FramePage'
import { Pagination } from '@/components/app/Pagination'
import { Person } from '@/components/app/Person'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { Pill } from '@/components/app/course/Pill'
import { SearchBox } from '@/components/app/course/Toolbar'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { formatPoints, formatTimeDay } from '@/features/exam/format'
import { useCursorPager } from '@/lib/use-cursor-pager'
import { cn } from '@/lib/utils'

import {
  examCandidatesQuery,
  type ExamCandidateRow,
} from './api'
import { ExamHeader, ExamPage, type ExamPageProps } from './ExamPage'
import { CANDIDATE_LABEL, CANDIDATE_TONE } from './format'
import { RegradeNotice } from './RegradeNotice'
import type { AttemptsSearch } from './search'

const PAGE_SIZE = 20

const TABS = [
  { state: undefined, label: 'Tất cả', count: 'all' },
  { state: 'PENDING_GRADING', label: CANDIDATE_LABEL.PENDING_GRADING, count: 'pendingGrading' },
  { state: 'GRADED', label: CANDIDATE_LABEL.GRADED, count: 'graded' },
] as const

type Props = {
  examId: string
  search: AttemptsSearch
  onSearchChange: (patch: Partial<AttemptsSearch>) => void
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
      perAttempt: true,
      limit: PAGE_SIZE,
      cursor: pager.cursor,
    }),
  )
  const { data } = query
  const nextCursor = data?.page.nextCursor

  return (
    <FramePage className="min-h-[640px]">
      <ExamHeader exam={exam} notice={notice} setNotice={setNotice} />
      <RegradeNotice examId={exam.id} />
      {data?.firstPendingAttemptId ? (
        <Alert variant="warning" role="note" className="mb-5" dismissible>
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
      <ListFrame
        label="Bài làm"
        scrollKey={`${pager.page}:${JSON.stringify(search)}`}
        footer={
          data?.items.length ? (
            <Pagination
              page={pager.page}
              pageSize={PAGE_SIZE}
              shown={data.items.length}
              totalCount={data.totalCount}
              unit="lượt làm"
              busy={query.isPlaceholderData}
              onPrevious={pager.page > 1 ? pager.previous : undefined}
              onNext={nextCursor ? () => pager.next(nextCursor) : undefined}
            />
          ) : null
        }
        toolbar={
          <>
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
          </>
        }
      >
        {query.isError && !data ? (
          <div className="p-5">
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
          <div role="status" aria-label="Đang tải bài làm" className="p-5">
            <div className="h-72 animate-pulse rounded-xl bg-subtle" />
          </div>
        ) : data.items.length === 0 && pager.page === 1 ? (
          <p role="status" className="px-5 py-14 text-center text-sm text-muted-foreground">
            {search.q || search.state ? 'Không có bài làm phù hợp.' : 'Chưa có bài làm nào.'}
          </p>
        ) : (
        <table
          aria-busy={query.isPlaceholderData}
          className={cn(
            'w-full min-w-[860px]',
            query.isPlaceholderData && 'opacity-60 transition-opacity',
          )}
        >
          <thead className={STICKY_HEAD}>
            <tr>
              <th className={HEAD}>Thí sinh</th>
              <th className={cn(HEAD, 'w-[90px]')}>Lượt</th>
              <th className={cn(HEAD, 'w-[160px]')}>Nộp lúc</th>
              <th className={cn(HEAD, 'w-[120px]')}>Điểm</th>
              <th className={cn(HEAD, 'w-[120px]')}>Trạng thái</th>
              <th className={cn(HEAD, 'w-[110px]')}>
                <span className="sr-only">Thao tác</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {data.items.map((row) => (
              <Row key={row.attempt?.id ?? row.user.id} examId={exam.id} row={row} />
            ))}
          </tbody>
        </table>
        )}
      </ListFrame>
    </FramePage>
  )
}

const HEAD = 'px-3 py-2.5 text-left text-xs font-medium text-muted-foreground first:pl-5 last:pr-5'
const CELL = 'px-3 py-3 align-middle text-sm first:pl-5 last:pr-5'

const Caption = ({ children }: { children: ReactNode }) => (
  <span className="block text-xs leading-[18px] text-muted-foreground">{children}</span>
)

/** One attempt. */
function Row({ examId, row }: { examId: string; row: ExamCandidateRow }) {
  const { attempt } = row
  if (!attempt) return null // never, listed per attempt
  const waiting = attempt.status === 'PENDING_GRADING'
  const extra = [
    row.extraAttempts ? `+${row.extraAttempts} lượt` : null,
    row.extraMinutes ? `+${row.extraMinutes} phút` : null,
  ].filter(Boolean)
  return (
    <tr className="border-t transition-colors hover:bg-muted/50">
      <td className={CELL}>
        <Person name={row.user.fullName}>
          {[row.user.email, row.user.departmentName].filter(Boolean).join(' · ')}
        </Person>
      </td>
      <td className={CELL}>
        {attempt.attemptNo}/{row.maxAttempts}
        {extra.length ? <Caption>{extra.join(', ')}</Caption> : null}
      </td>
      <td className={cn(CELL, 'text-[13px] whitespace-nowrap text-text-secondary')}>
        {attempt.submittedAt ? formatTimeDay(attempt.submittedAt) : '—'}
        {attempt.autoSubmitted ? <Caption>Tự nộp khi hết giờ</Caption> : null}
      </td>
      <td className={CELL}>
        {attempt.score === null || attempt.maxScore === null ? (
          '—'
        ) : (
          <>
            <span className="font-semibold">
              {formatPoints(attempt.score)}/{formatPoints(attempt.maxScore)}
            </span>
            {attempt.passed === null ? null : (
              <Caption>{attempt.passed ? 'Đạt' : 'Chưa đạt'}</Caption>
            )}
          </>
        )}
      </td>
      <td className={CELL}>
        <Pill tone={CANDIDATE_TONE[row.state]}>{CANDIDATE_LABEL[row.state]}</Pill>
      </td>
      <td className={cn(CELL, 'text-right')}>
        {attempt.submittedAt ? (
          <Button
            asChild
            variant={waiting ? 'default' : 'outline'}
            size="s"
            className={waiting ? undefined : 'border-input bg-surface'}
          >
            <Link
              to="/teach/exams/$examId/attempts/$attemptId"
              params={{ examId, attemptId: attempt.id }}
              aria-label={`${waiting ? 'Chấm' : 'Xem'} lượt ${attempt.attemptNo} của ${row.user.fullName}`}
            >
              {waiting ? 'Chấm' : 'Xem'}
            </Link>
          </Button>
        ) : null}
      </td>
    </tr>
  )
}
