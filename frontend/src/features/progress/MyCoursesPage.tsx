import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { Calendar, UserRound } from 'lucide-react'

import { BookIcon } from '@/components/app/BookIcon'
import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import type { CourseItem } from '@/components/app/course/CourseItems'
import { CourseResults } from '@/components/app/course/CourseResults'
import {
  actionLabel,
  formatDay,
  formatInstructors,
  LEVEL_LABEL,
  vnDay,
  type EnrollmentType,
} from '@/components/app/course/format'
import {
  FilterButton,
  FilterGroup,
  SearchBox,
  Toolbar,
  ViewSwitch,
} from '@/components/app/course/Toolbar'
import { PAGE_SIZE } from '@/components/app/course/view'
import { Button } from '@/components/ui/button'
import { useCursorPager } from '@/lib/use-cursor-pager'

import { myEnrollmentsQuery, type EnrollmentRow } from './api'
import type { MyCoursesSearch } from './search'

const TABS = [
  { status: undefined, label: 'Tất cả', count: 'all' },
  { status: 'IN_PROGRESS', label: 'Đang học', count: 'inProgress' },
  { status: 'NOT_STARTED', label: 'Chưa bắt đầu', count: 'notStarted' },
  { status: 'COMPLETED', label: 'Hoàn thành', count: 'completed' },
] as const

const TYPES: { value: EnrollmentType; label: string }[] = [
  { value: 'SELF', label: 'Tự đăng ký' },
  { value: 'ASSIGNED', label: 'Chỉ định' },
]

function toItem(row: EnrollmentRow): CourseItem {
  const completed = row.learningStatus === 'COMPLETED'
  const completedOn =
    completed && row.completedAt ? `Hoàn thành ${formatDay(vnDay(row.completedAt))}` : null
  const lessons = `${row.completedLessonCount}/${row.lessonCount} bài`
  const instructors = formatInstructors(row.instructorNames)
  return {
    id: row.id,
    slug: row.courseSlug,
    title: row.courseTitle,
    coverUrl: row.coverUrl,
    tags: [
      { label: LEVEL_LABEL[row.level] },
      ...(row.type === 'ASSIGNED' ? [{ label: 'Chỉ định', tone: 'brand' as const }] : []),
    ],
    dueState: row.dueState,
    gridMeta:
      completedOn ?? `${row.dueDate ? `Hạn ${formatDay(row.dueDate)}` : 'Không có hạn'} · ${lessons}`,
    listMeta: [
      {
        icon: <Calendar />,
        text:
          completedOn ??
          (row.dueDate
            ? `${formatDay(vnDay(row.enrolledAt))} – ${formatDay(row.dueDate, true)}`
            : 'Không giới hạn'),
      },
      { icon: <BookIcon />, text: `${lessons} học` },
      ...(instructors ? [{ icon: <UserRound />, text: instructors }] : []),
    ],
    progress: { pct: row.progressPct, completed },
    action: actionLabel(row.learningStatus === 'NOT_STARTED' ? 0 : 1, completed),
  }
}

type MyCoursesPageProps = {
  search: MyCoursesSearch
  onSearchChange: (patch: Partial<MyCoursesSearch>) => void
}

/** SCR-L02 Khóa học của tôi (UC-02 step 1). Figma 318:17169, 318:17645, 363:20917. */
export function MyCoursesPage({ search, onSearchChange }: MyCoursesPageProps) {
  const view = search.view ?? 'grid'
  const pager = useCursorPager(JSON.stringify(search))
  const query = useQuery(
    myEnrollmentsQuery({
      q: search.q,
      status: search.status,
      type: search.type,
      limit: PAGE_SIZE,
      cursor: pager.cursor,
    }),
  )
  const header = (
    <PageHeader title="Khóa học của tôi" description="Các khóa học bạn được giao và tự đăng ký." />
  )

  // No course at all: Figma shows neither tabs nor search.
  if (!search.q && !search.type && !query.isPlaceholderData && query.data?.counts.all === 0) {
    return (
      <>
        {header}
        <EmptyState
          title="Bạn chưa có khóa học nào"
          description="Khi giảng viên chỉ định khóa cho bạn, khóa sẽ hiện ở đây. Bạn cũng có thể tự đăng ký các khóa đang mở trong Danh mục."
          action={
            <Button asChild size="m">
              <Link to="/courses">Khám phá Danh mục khóa học</Link>
            </Button>
          }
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
            label="Trạng thái học"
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
            itemClassName="gap-2 px-3.5 text-sm font-medium aria-pressed:font-semibold"
          />
        }
      >
        <SearchBox
          value={search.q ?? ''}
          placeholder="Tìm trong khóa học của tôi…"
          onChange={(q) => onSearchChange({ q: q || undefined })}
        />
        <FilterButton
          activeCount={search.type ? 1 : 0}
          onClear={() => onSearchChange({ type: undefined })}
        >
          <FilterGroup
            label="Loại tham gia"
            options={TYPES}
            value={search.type}
            onChange={(type) => onSearchChange({ type })}
          />
        </FilterButton>
        <ViewSwitch
          view={view}
          onChange={(v) => onSearchChange({ view: v === 'list' ? 'list' : undefined })}
        />
      </Toolbar>
      <CourseResults
        view={view}
        pager={pager}
        query={query}
        items={query.data?.items.map(toItem)}
        totalCount={query.data?.totalCount ?? 0}
        nextCursor={query.data?.page.nextCursor}
        empty={
          <EmptyState
            title="Không tìm thấy khóa học phù hợp"
            description="Thử từ khóa khác hoặc bỏ bớt bộ lọc trạng thái, loại tham gia."
            action={
              <Button
                variant="outline"
                size="m"
                className="bg-surface"
                onClick={() =>
                  onSearchChange({ q: undefined, status: undefined, type: undefined })
                }
              >
                Xóa bộ lọc
              </Button>
            }
          />
        }
      />
    </>
  )
}
