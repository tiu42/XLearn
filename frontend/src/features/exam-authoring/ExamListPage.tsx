import type { ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { ChevronRight, ClipboardCheck, Plus } from 'lucide-react'

import coverPlaceholder from '@/assets/course/cover-placeholder.png'
import { EmptyState } from '@/components/app/EmptyState'
import { FilterMenu } from '@/components/app/FilterMenu'
import { FramePage, ListFrame, STICKY_HEAD } from '@/components/app/FramePage'
import { PageHeader } from '@/components/app/PageHeader'
import { Pagination } from '@/components/app/Pagination'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { formatDay, vnDay } from '@/components/app/course/format'
import { Pill } from '@/components/app/course/Pill'
import { SearchBox } from '@/components/app/course/Toolbar'
import { Button } from '@/components/ui/button'
import { authoringCoursesQuery } from '@/features/authoring/api'
import { formatTime } from '@/features/exam/format'
import { useCursorPager } from '@/lib/use-cursor-pager'
import { cn } from '@/lib/utils'

import {
  authoringExamsQuery,
  type AuthoringExamRow,
  type AuthoringExamsPage,
  type AuthoringExamState,
} from './api'
import { STATE_LABEL, STATE_TONE } from './format'
import type { ExamsSearch } from './search'

const PAGE_SIZE = 10

const TABS: {
  state: AuthoringExamState | undefined
  label: string
  count: keyof AuthoringExamsPage['counts']
}[] = [
  { state: undefined, label: 'Tất cả', count: 'all' },
  { state: 'DRAFT', label: STATE_LABEL.DRAFT, count: 'draft' },
  { state: 'UPCOMING', label: STATE_LABEL.UPCOMING, count: 'upcoming' },
  { state: 'ONGOING', label: STATE_LABEL.ONGOING, count: 'ongoing' },
  { state: 'ENDED', label: STATE_LABEL.ENDED, count: 'ended' },
  { state: 'ARCHIVED', label: STATE_LABEL.ARCHIVED, count: 'archived' },
]

/** SCR-I10 Kỳ thi (UC-20). Figma 349:18729, without its figures. An admin sees every exam here. */
export function ExamListPage({
  manager,
  search,
  onSearchChange,
}: {
  /** A training manager: creates exams (22/12/2026). */
  manager: boolean
  search: ExamsSearch
  onSearchChange: (patch: Partial<ExamsSearch>) => void
}) {
  const pager = useCursorPager(JSON.stringify(search))
  const query = useQuery(
    authoringExamsQuery({
      q: search.q,
      state: search.state,
      courseId: search.course,
      limit: PAGE_SIZE,
      cursor: pager.cursor,
    }),
  )
  const courses = useQuery(authoringCoursesQuery({ limit: 100 }))
  const exams = query.data?.items
  const createButton = manager ? (
    <Button asChild size="m">
      <Link to="/teach/exams/new">
        <Plus aria-hidden />
        Tạo kỳ thi
      </Link>
    </Button>
  ) : undefined
  const header = (
    <div className="flex flex-wrap items-start justify-between gap-x-4">
      <PageHeader title="Kỳ thi" description="Tạo đề, gán thí sinh, chấm bài và công bố điểm." />
      <div className="mb-6">{createButton}</div>
    </div>
  )

  if (
    !search.q &&
    !search.course &&
    !query.isPlaceholderData &&
    query.data?.counts.all === 0
  ) {
    return (
      <>
        {header}
        <EmptyState
          icon={<ClipboardCheck />}
          title="Bạn chưa phụ trách kỳ thi nào"
          description={
            manager
              ? 'Tạo kỳ thi đầu tiên. Kỳ thi mới là bản nháp, thí sinh chưa thấy.'
              : 'Kỳ thi của các khóa bạn soạn, hoặc kỳ thi bạn được mời, sẽ hiện ở đây.'
          }
          action={createButton}
        />
      </>
    )
  }

  let results
  let footer
  if (query.isError && !exams) {
    results = (
      <div className="p-5">
        <EmptyState
          icon={<ClipboardCheck />}
          title="Không tải được danh sách kỳ thi"
          description="Kiểm tra kết nối mạng rồi thử lại."
          action={
            <Button size="m" onClick={() => void query.refetch()}>
              Thử lại
            </Button>
          }
        />
      </div>
    )
  } else if (!exams) {
    results = (
      <div role="status" aria-label="Đang tải danh sách kỳ thi" className="p-5">
        <div className="h-72 animate-pulse rounded-xl bg-subtle" />
      </div>
    )
  } else if (exams.length === 0 && pager.page === 1) {
    results = (
      <div className="p-5">
        <EmptyState
          icon={<ClipboardCheck />}
          title="Không tìm thấy kỳ thi phù hợp"
          description="Thử từ khóa khác hoặc bỏ bớt bộ lọc."
          action={
            <Button
              variant="outline"
              size="m"
              className="bg-surface"
              onClick={() => onSearchChange({ q: undefined, state: undefined, course: undefined })}
            >
              Xóa bộ lọc
            </Button>
          }
        />
      </div>
    )
  } else {
    const nextCursor = query.data?.page.nextCursor
    results = <ExamTable exams={exams} stale={query.isPlaceholderData} />
    footer = (
      <Pagination
        page={pager.page}
        pageSize={PAGE_SIZE}
        shown={exams.length}
        totalCount={query.data?.totalCount ?? 0}
        unit="kỳ thi"
        busy={query.isPlaceholderData}
        onPrevious={pager.page > 1 ? pager.previous : undefined}
        onNext={nextCursor ? () => pager.next(nextCursor) : undefined}
      />
    )
  }

  return (
    <FramePage className="min-h-[520px]">
      {header}
      <ListFrame
        label="Danh sách kỳ thi"
        scrollKey={`${pager.page}:${JSON.stringify(search)}`}
        footer={footer}
        toolbar={
          <>
            <SearchBox
              value={search.q ?? ''}
              placeholder="Tìm theo tên kỳ thi…"
              className="sm:w-[240px]"
              onChange={(q) => onSearchChange({ q: q || undefined })}
            />
            <SegmentedControl
              label="Trạng thái kỳ thi"
              options={TABS.map((tab) => ({
                value: tab.state,
                label: tab.label,
                content: (
                  <>
                    {tab.label}
                    <span className="text-xs font-medium text-muted-foreground">
                      {query.data?.counts[tab.count]}
                    </span>
                  </>
                ),
              }))}
              value={search.state}
              onChange={(state) => onSearchChange({ state })}
              itemClassName="gap-2 px-3 text-sm font-medium aria-pressed:font-semibold"
            />
            <div className="ml-auto">
              <FilterMenu
                label="Khóa học"
                options={(courses.data?.items ?? []).map((c) => ({ value: c.id, label: c.title }))}
                value={search.course}
                onChange={(course) => onSearchChange({ course })}
              />
            </div>
          </>
        }
      >
        {results}
      </ListFrame>
    </FramePage>
  )
}

const HEAD = 'px-3 py-2.5 text-left text-xs font-medium text-muted-foreground first:pl-5 last:pr-5'
const CELL = 'px-3 py-3.5 align-middle first:pl-5 last:pr-5'

const Caption = ({ children }: { children: ReactNode }) => (
  <span className="block text-xs leading-[18px] text-muted-foreground">{children}</span>
)

/** "09:00 05/12 – 11:00 05/12" */
function times({ openAt, closeAt }: AuthoringExamRow): string {
  const at = (timestamp: string) => `${formatTime(timestamp)} ${formatDay(vnDay(timestamp))}`
  if (!openAt) return closeAt ? `Đóng ${at(closeAt)}` : 'Chưa đặt lịch'
  return closeAt ? `${at(openAt)} – ${at(closeAt)}` : `Từ ${at(openAt)}`
}

/** What needs doing next, or how far it is. */
function stateCaption(exam: AuthoringExamRow): string {
  if (exam.candidateCount === 0) return 'Chưa gán thí sinh'
  if (exam.pendingGradingCount > 0) return `${exam.pendingGradingCount} bài chờ chấm`
  if (exam.submittedCount > 0 && exam.state !== 'ONGOING') {
    return exam.resultsPublished ? 'Đã công bố điểm' : 'Chưa công bố điểm'
  }
  return exam.state === 'DRAFT' || exam.state === 'UPCOMING' ? '' : `${exam.submittedCount} đã nộp`
}

function ExamTable({ exams, stale }: { exams: AuthoringExamRow[]; stale: boolean }) {
  return (
    <table
      aria-busy={stale}
      className={cn('w-full min-w-[900px]', stale && 'opacity-60 transition-opacity')}
    >
      <thead className={STICKY_HEAD}>
        <tr>
          <th className={HEAD}>Kỳ thi</th>
          <th className={cn(HEAD, 'w-[220px]')}>Thời gian mở</th>
          <th className={cn(HEAD, 'w-[100px]')}>Thí sinh</th>
          <th className={cn(HEAD, 'w-[120px]')}>SEB</th>
          <th className={cn(HEAD, 'w-[160px]')}>Trạng thái</th>
          <th className={cn(HEAD, 'w-[52px]')} aria-hidden />
        </tr>
      </thead>
      <tbody>
        {exams.map((exam) => (
          <tr key={exam.id} className="relative border-t transition-colors hover:bg-muted/50">
            <td className={CELL}>
              <div className="flex items-center gap-3">
                <img
                  src={exam.coverUrl ?? coverPlaceholder}
                  alt=""
                  loading="lazy"
                  className="h-9 w-16 shrink-0 rounded-md object-cover"
                />
                <div className="min-w-0">
                  {/* Covers the row, so the whole row opens the exam with one link to tab to. */}
                  <Link
                    to="/teach/exams/$examId"
                    params={{ examId: exam.id }}
                    className="line-clamp-2 scroll-mt-14 text-sm leading-[21px] font-semibold break-words outline-none after:absolute after:inset-0 focus-visible:after:ring-3 focus-visible:after:ring-ring/50 focus-visible:after:ring-inset"
                  >
                    {exam.title}
                  </Link>
                  <Caption>
                    {exam.course ? `${exam.course.code} · ${exam.course.title}` : 'Kỳ thi độc lập'}
                  </Caption>
                </div>
              </div>
            </td>
            <td className={cn(CELL, 'text-[13px] leading-5 text-text-secondary')}>
              {times(exam)}
            </td>
            <td className={cn(CELL, 'text-sm font-semibold')}>{exam.candidateCount}</td>
            <td className={cn(CELL, 'text-[13px] text-text-secondary')}>
              {exam.requireSeb ? 'Yêu cầu SEB' : 'Không'}
            </td>
            <td className={CELL}>
              <Pill tone={STATE_TONE[exam.state]}>{STATE_LABEL[exam.state]}</Pill>
              <Caption>{stateCaption(exam)}</Caption>
            </td>
            <td className={CELL}>
              <ChevronRight aria-hidden className="size-4 text-muted-foreground" />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
