import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { SearchX, UserPlus, Users } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { FramePage, ListFrame, STICKY_HEAD } from '@/components/app/FramePage'
import { Pagination } from '@/components/app/Pagination'
import { Person } from '@/components/app/Person'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { Pill } from '@/components/app/course/Pill'
import { SearchBox } from '@/components/app/course/Toolbar'
import { Button } from '@/components/ui/button'
import { useCursorPager } from '@/lib/use-cursor-pager'
import { cn } from '@/lib/utils'

import { examCandidatesQuery, type ExamCandidateRow } from './api'
import { CandidatesDialog } from './CandidatesDialog'
import { isLocked } from './errors'
import { ExamHeader, ExamPage, LockedNotice, OwnerOnlyNotice, type ExamPageProps } from './ExamPage'
import { CANDIDATE_LABEL, CANDIDATE_TONE } from './format'
import { OverrideDialog } from './OverrideDialog'
import type { ExamCandidatesSearch } from './search'

const PAGE_SIZE = 20

const TABS = [
  { state: undefined, label: 'Tất cả', count: 'all' },
  { state: 'IN_PROGRESS', label: CANDIDATE_LABEL.IN_PROGRESS, count: 'inProgress' },
  { state: 'NOT_STARTED', label: CANDIDATE_LABEL.NOT_STARTED, count: 'notStarted' },
] as const

type Props = {
  examId: string
  search: ExamCandidatesSearch
  onSearchChange: (patch: Partial<ExamCandidatesSearch>) => void
}

/** SCR-I11, tab "Thí sinh" (UC-20 step 4): the people the exam reaches now, like the learners of
 * a course; who they are is chosen in CandidatesDialog. */
export function CandidatesPage({ examId, ...props }: Props) {
  return <ExamPage examId={examId}>{(page) => <Candidates {...page} {...props} />}</ExamPage>
}

function Candidates({
  exam,
  etag,
  reload,
  notice,
  setNotice,
  search: { q, state },
  onSearchChange,
}: ExamPageProps & Omit<Props, 'examId'>) {
  const filters = JSON.stringify([q, state])
  const pager = useCursorPager(filters)
  const query = useQuery(
    examCandidatesQuery(exam.id, { q, state, limit: PAGE_SIZE, cursor: pager.cursor }),
  )
  const [choosing, setChoosing] = useState(false)
  const [changing, setChanging] = useState<ExamCandidateRow | null>(null)
  /** Candidates are the owner's to choose (22/12/2026). */
  const owner = exam.myRole === 'OWNER'
  const { data } = query
  const nextCursor = data?.page.nextCursor
  const addButton = owner ? (
    <Button
      size="m"
      disabled={isLocked(exam)}
      onClick={() => {
        setNotice(null)
        setChoosing(true)
      }}
    >
      <UserPlus aria-hidden />
      Thêm thí sinh
    </Button>
  ) : null

  let results
  if (query.isError && !data) {
    results = (
      <div className="p-5">
        <EmptyState
          icon={<Users />}
          title="Không tải được danh sách thí sinh"
          description="Kiểm tra kết nối mạng rồi thử lại."
          action={
            <Button size="m" onClick={() => void query.refetch()}>
              Thử lại
            </Button>
          }
        />
      </div>
    )
  } else if (!data) {
    results = (
      <div role="status" aria-label="Đang tải danh sách thí sinh" className="p-5">
        <div className="h-72 animate-pulse rounded-xl bg-subtle" />
      </div>
    )
  } else if (data.items.length === 0 && pager.page === 1) {
    results = (
      <div className="p-5">
        {q || state ? (
          <EmptyState
            icon={<SearchX />}
            title="Không có thí sinh phù hợp"
            description="Thử từ khóa hoặc trạng thái khác."
            action={
              <Button size="m" onClick={() => onSearchChange({ q: undefined, state: undefined })}>
                Xóa bộ lọc
              </Button>
            }
          />
        ) : (
          <EmptyState
            icon={<Users />}
            title="Kỳ thi chưa có thí sinh"
            description="Thêm thí sinh theo khóa học, phòng ban, nhóm hoặc từng người."
            action={addButton}
          />
        )}
      </div>
    )
  } else {
    results = (
      <CandidateTable
        rows={data.items}
        stale={query.isPlaceholderData}
        // The owner's, and only of a published exam (the server refuses otherwise).
        onChange={
          owner && exam.state !== 'DRAFT' && exam.state !== 'ARCHIVED' ? setChanging : undefined
        }
      />
    )
  }

  return (
    <FramePage className="min-h-[640px]">
      <ExamHeader exam={exam} notice={notice} setNotice={setNotice}>
        {addButton}
      </ExamHeader>
      {owner ? null : <OwnerOnlyNotice exam={exam} what="Danh sách thí sinh" />}
      <LockedNotice exam={exam} />
      <ListFrame
        label="Danh sách thí sinh"
        scrollKey={`${pager.page}:${filters}`}
        footer={
          data?.items.length ? (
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
          ) : null
        }
        toolbar={
          <>
            <SearchBox
              value={q ?? ''}
              placeholder="Tìm theo tên, email, mã nhân viên…"
              onChange={(next) => onSearchChange({ q: next || undefined })}
            />
            <SegmentedControl
              label="Trạng thái thí sinh"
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
              value={state}
              onChange={(next) => onSearchChange({ state: next })}
              itemClassName="gap-2 px-3 text-sm font-medium aria-pressed:font-semibold"
            />
          </>
        }
      >
        {results}
      </ListFrame>
      {choosing ? (
        <CandidatesDialog
          key={etag}
          exam={exam}
          etag={etag}
          reload={reload}
          onClose={() => setChoosing(false)}
          onSaved={(count) => {
            setChoosing(false)
            setNotice(`Đã lưu: ${count} thí sinh.`)
          }}
        />
      ) : null}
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
    </FramePage>
  )
}

const HEAD = 'px-3 py-2.5 text-left text-xs font-medium text-muted-foreground first:pl-5 last:pr-5'
const CELL = 'px-3 py-3 align-middle text-sm first:pl-5 last:pr-5'

function CandidateTable({
  rows,
  stale,
  onChange,
}: {
  rows: ExamCandidateRow[]
  stale: boolean
  /** Gives one more attempts or time; none for who may not. */
  onChange?: (row: ExamCandidateRow) => void
}) {
  return (
    <table
      aria-busy={stale}
      className={cn('w-full min-w-[820px]', stale && 'opacity-60 transition-opacity')}
    >
      <thead className={STICKY_HEAD}>
        <tr>
          <th className={HEAD}>Thí sinh</th>
          <th className={cn(HEAD, 'w-[30%]')}>Phòng ban</th>
          <th className={cn(HEAD, 'w-[140px]')}>Lượt đã dùng</th>
          <th className={cn(HEAD, 'w-[140px]')}>Trạng thái</th>
          {onChange ? <th className={cn(HEAD, 'w-[130px] text-right')}>Cấp thêm</th> : null}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.user.id} className="border-t transition-colors hover:bg-muted/50">
            <td className={CELL}>
              <Person name={row.user.fullName}>{row.user.email}</Person>
            </td>
            <td className={cn(CELL, 'text-text-secondary')}>{row.user.departmentName ?? '—'}</td>
            <td className={CELL}>
              {row.attempts.length}/{row.maxAttempts}
              {row.extraAttempts || row.extraMinutes ? (
                <span className="block text-xs leading-[18px] text-muted-foreground">
                  {[
                    row.extraAttempts ? `+${row.extraAttempts} lượt` : null,
                    row.extraMinutes ? `+${row.extraMinutes} phút` : null,
                  ]
                    .filter(Boolean)
                    .join(', ')}
                </span>
              ) : null}
            </td>
            <td className={CELL}>
              <Pill tone={CANDIDATE_TONE[row.state]}>{CANDIDATE_LABEL[row.state]}</Pill>
            </td>
            {onChange ? (
              <td className={cn(CELL, 'text-right')}>
                <Button
                  variant="outline"
                  size="s"
                  className="border-input bg-surface"
                  aria-label={`Cấp thêm lượt hoặc thời gian cho ${row.user.fullName}`}
                  onClick={() => onChange(row)}
                >
                  Cấp thêm
                </Button>
              </td>
            ) : null}
          </tr>
        ))}
      </tbody>
    </table>
  )
}
