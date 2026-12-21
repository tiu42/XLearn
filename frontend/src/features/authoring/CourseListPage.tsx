import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { ChevronDown, Plus } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { Pagination } from '@/components/app/Pagination'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { SearchBox } from '@/components/app/course/Toolbar'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { categoriesQuery } from '@/features/catalog/api'
import { useCursorPager } from '@/lib/use-cursor-pager'

import { authoringCoursesQuery, type AuthoringCoursesPage } from './api'
import { CourseTable, CourseTableSkeleton } from './CourseTable'
import { categoryOptions, pctLabel, STATUS_LABEL } from './format'
import type { AuthoringCoursesSearch } from './search'

const PAGE_SIZE = 10

const TABS = [
  { status: undefined, label: 'Tất cả', count: 'all' },
  { status: 'PUBLISHED', label: STATUS_LABEL.PUBLISHED, count: 'published' },
  { status: 'DRAFT', label: STATUS_LABEL.DRAFT, count: 'draft' },
  { status: 'ARCHIVED', label: STATUS_LABEL.ARCHIVED, count: 'archived' },
] as const

function Stats({ stats }: { stats: AuthoringCoursesPage['stats'] | undefined }) {
  const cards = [
    {
      label: 'Đã xuất bản',
      value: stats?.publishedCount,
      caption: stats?.unpublishedChangesCount
        ? `${stats.unpublishedChangesCount} khóa có bản nháp chưa xuất bản`
        : 'Không có thay đổi chờ xuất bản',
    },
    { label: 'Bản nháp', value: stats?.draftCount, caption: 'Người học chưa thấy' },
    {
      label: 'Người học đang học',
      value: stats?.activeLearnerCount,
      caption: stats
        ? `${stats.activeAssignedCount} chỉ định · ${stats.activeLearnerCount - stats.activeAssignedCount} tự đăng ký`
        : '',
    },
    {
      label: 'Tỉ lệ hoàn thành',
      value: stats && (stats.completedPct === null ? '—' : pctLabel(stats.completedPct)),
      caption: 'Trung bình các khóa đã xuất bản',
    },
  ]
  return (
    <dl className="mb-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {cards.map((card) => (
        <div key={card.label} className="flex flex-col gap-1 rounded-2xl border bg-card p-4">
          <dt className="text-[13px] leading-5 text-muted-foreground">{card.label}</dt>
          <dd className="text-[26px] leading-[34px] font-bold">{card.value ?? '…'}</dd>
          <dd className="min-h-[18px] text-xs leading-[18px] font-medium text-muted-foreground">
            {stats ? card.caption : null}
          </dd>
        </div>
      ))}
    </dl>
  )
}

function CategoryFilter({
  value,
  onChange,
}: {
  value: string | undefined
  onChange: (value: string | undefined) => void
}) {
  const options = categoryOptions(useQuery(categoriesQuery).data ?? [])
  const current = options.find((o) => o.value === value)?.label.replace(/^– /, '')
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" size="s" className="border-input bg-surface font-medium">
          <span className="max-w-56 truncate">
            Danh mục: {value ? (current ?? 'Đang chọn') : 'Tất cả'}
          </span>
          <ChevronDown aria-hidden className="text-muted-foreground" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-64">
        <DropdownMenuRadioGroup
          value={value ?? ''}
          onValueChange={(next) => onChange(next || undefined)}
        >
          {[{ value: '', label: 'Tất cả' }, ...options].map((option) => (
            <DropdownMenuRadioItem key={option.value} value={option.value} className="py-2 pl-2.5">
              {option.label}
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

type CourseListPageProps = {
  search: AuthoringCoursesSearch
  onSearchChange: (patch: Partial<AuthoringCoursesSearch>) => void
}

/**
 * SCR-I02 Khóa học của tôi (UC-15). Figma 346:18519. An admin sees every course here. The row
 * ends with a "⋯" menu instead of Figma's arrow, and shows the cover instead of an icon.
 */
export function CourseListPage({ search, onSearchChange }: CourseListPageProps) {
  const pager = useCursorPager(JSON.stringify(search))
  const query = useQuery(
    authoringCoursesQuery({
      q: search.q,
      status: search.status,
      categoryId: search.category,
      limit: PAGE_SIZE,
      cursor: pager.cursor,
    }),
  )
  const courses = query.data?.items
  const createButton = (
    <Button asChild size="m">
      <Link to="/teach/courses/new">
        <Plus aria-hidden />
        Tạo khóa
      </Link>
    </Button>
  )
  const header = (
    <div className="flex flex-wrap items-start justify-between gap-x-4">
      <PageHeader
        title="Khóa học của tôi"
        description="Các khóa bạn phụ trách: tạo, chỉnh sửa, lưu trữ."
      />
      <div className="mb-6">{createButton}</div>
    </div>
  )

  if (
    !search.q &&
    !search.category &&
    !query.isPlaceholderData &&
    query.data?.counts.all === 0
  ) {
    return (
      <>
        {header}
        <EmptyState
          title="Bạn chưa phụ trách khóa học nào"
          description="Tạo khóa đầu tiên. Khóa mới là bản nháp, người học chưa thấy."
          action={createButton}
        />
      </>
    )
  }

  let results
  if (query.isError && !courses) {
    results = (
      <div className="border-t p-5">
        <EmptyState
          title="Không tải được danh sách khóa học"
          description="Kiểm tra kết nối mạng rồi thử lại."
          action={
            <Button size="m" onClick={() => void query.refetch()}>
              Thử lại
            </Button>
          }
        />
      </div>
    )
  } else if (!courses) {
    results = <CourseTableSkeleton />
  } else if (courses.length === 0 && pager.page === 1) {
    results = (
      <div className="border-t p-5">
        <EmptyState
          title="Không tìm thấy khóa học phù hợp"
          description="Thử từ khóa khác hoặc bỏ bớt bộ lọc."
          action={
            <Button
              variant="outline"
              size="m"
              className="bg-surface"
              onClick={() =>
                onSearchChange({ q: undefined, status: undefined, category: undefined })
              }
            >
              Xóa bộ lọc
            </Button>
          }
        />
      </div>
    )
  } else {
    const nextCursor = query.data?.page.nextCursor
    results = (
      <>
        <CourseTable courses={courses} stale={query.isPlaceholderData} />
        <div className="border-t px-5 pb-4 [&>nav]:mt-0 [&>nav]:border-t-0">
          <Pagination
            page={pager.page}
            pageSize={PAGE_SIZE}
            shown={courses.length}
            totalCount={query.data?.totalCount ?? 0}
            unit="khóa học"
            busy={query.isPlaceholderData}
            onPrevious={pager.page > 1 ? pager.previous : undefined}
            onNext={nextCursor ? () => pager.next(nextCursor) : undefined}
          />
        </div>
      </>
    )
  }

  return (
    <>
      {header}
      <Stats stats={query.data?.stats} />
      <section aria-label="Danh sách khóa học" className="overflow-hidden rounded-2xl border bg-card">
        <div className="flex flex-wrap items-center gap-3 px-5 py-4">
          <SearchBox
            value={search.q ?? ''}
            placeholder="Tìm theo tên, mã khóa…"
            onChange={(q) => onSearchChange({ q: q || undefined })}
          />
          <SegmentedControl
            label="Trạng thái khóa học"
            options={TABS.map((tab) => ({
              value: tab.status,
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
            value={search.status}
            onChange={(status) => onSearchChange({ status })}
            itemClassName="gap-2 px-3 text-sm font-medium aria-pressed:font-semibold"
          />
          <div className="ml-auto">
            <CategoryFilter
              value={search.category}
              onChange={(category) => onSearchChange({ category })}
            />
          </div>
        </div>
        {results}
      </section>
    </>
  )
}
