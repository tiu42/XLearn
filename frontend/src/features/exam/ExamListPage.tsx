import { useQuery } from '@tanstack/react-query'
import { ClipboardCheck } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { Pagination } from '@/components/app/Pagination'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { SearchBox, Toolbar } from '@/components/app/course/Toolbar'
import { Button } from '@/components/ui/button'
import { useCursorPager } from '@/lib/use-cursor-pager'

import { myExamsQuery } from './api'
import { ExamItems, ExamItemsSkeleton } from './ExamItems'
import type { ExamsSearch } from './search'

/** Exams on a page, as courses. */
const PAGE_SIZE = 10

// Sắp/Đang/Đã diễn ra follow the exam's opening and closing times only (20/12/2026).
const TABS = [
  { state: undefined, label: 'Tất cả', count: 'all' },
  { state: 'ONGOING', label: 'Đang diễn ra', count: 'ongoing' },
  { state: 'UPCOMING', label: 'Sắp diễn ra', count: 'upcoming' },
  { state: 'ENDED', label: 'Đã diễn ra', count: 'ended' },
] as const

type ExamListPageProps = {
  search: ExamsSearch
  onSearchChange: (patch: Partial<ExamsSearch>) => void
}

/** SCR-L10 Kỳ thi (UC-09). Figma 318:18547, 318:18593, 365:21684. No AI on exam screens. */
export function ExamListPage({ search, onSearchChange }: ExamListPageProps) {
  const pager = useCursorPager(JSON.stringify(search))
  const query = useQuery(
    myExamsQuery({ q: search.q, state: search.state, limit: PAGE_SIZE, cursor: pager.cursor }),
  )
  const header = (
    <PageHeader title="Kỳ thi" description="Các kỳ thi được giao cho bạn và lịch thi." />
  )

  // No exam at all (UC-09 2a): Figma shows neither tabs nor search.
  if (!search.q && !query.isPlaceholderData && query.data?.counts.all === 0) {
    return (
      <>
        {header}
        <EmptyState
          icon={<ClipboardCheck />}
          title="Bạn chưa có kỳ thi nào"
          description="Khi giảng viên gán bạn vào một kỳ thi, kỳ thi sẽ hiện ở đây kèm thời gian mở và đóng."
        />
      </>
    )
  }

  const exams = query.data?.items
  let results
  if (query.isError && !exams) {
    results = (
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
    )
  } else if (!exams) {
    results = <ExamItemsSkeleton />
  } else if (exams.length === 0 && pager.page === 1) {
    results = (
      <EmptyState
        icon={<ClipboardCheck />}
        title="Không tìm thấy kỳ thi phù hợp"
        description="Thử từ khóa khác hoặc chọn trạng thái khác."
        action={
          <Button
            variant="outline"
            size="m"
            className="bg-surface"
            onClick={() => onSearchChange({ q: undefined, state: undefined })}
          >
            Xóa bộ lọc
          </Button>
        }
      />
    )
  } else {
    const nextCursor = query.data?.page.nextCursor
    results = (
      <>
        <ExamItems exams={exams} stale={query.isPlaceholderData} />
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
      </>
    )
  }

  return (
    <>
      {header}
      <Toolbar
        left={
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
            itemClassName="gap-2 px-3.5 text-sm font-medium aria-pressed:font-semibold"
          />
        }
      >
        <SearchBox
          value={search.q ?? ''}
          placeholder="Tìm kỳ thi…"
          onChange={(q) => onSearchChange({ q: q || undefined })}
        />
      </Toolbar>
      {results}
    </>
  )
}
