import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { BarChart3 } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { Pagination } from '@/components/app/Pagination'
import { SearchBox } from '@/components/app/course/Toolbar'
import { Pill } from '@/components/app/course/Pill'
import { Button } from '@/components/ui/button'
import { authoringCoursesQuery } from '@/features/authoring/api'
import { STATUS_LABEL, STATUS_TONE } from '@/features/authoring/format'
import { useCursorPager } from '@/lib/use-cursor-pager'
import { cn } from '@/lib/utils'

import { pct } from './format'

const PAGE_SIZE = 20
const CELL = 'px-5 py-3 align-middle'

/** "Báo cáo" of the sidebar: the courses one manages, each opening its report (UC-21 step 1). */
export function ReportCoursesPage() {
  const [q, setQ] = useState('')
  const pager = useCursorPager(q)
  const query = useQuery(
    authoringCoursesQuery({ q: q || undefined, limit: PAGE_SIZE, cursor: pager.cursor }),
  )
  const courses = query.data?.items
  return (
    <>
      <PageHeader
        title="Báo cáo"
        description="Chọn một khóa học để xem tình hình học, tuân thủ và xuất Excel."
      />
      <section className="overflow-hidden rounded-2xl border bg-card">
        <div className="px-5 py-4">
          <SearchBox
            value={q}
            placeholder="Tìm khóa học…"
            className="sm:w-[280px]"
            onChange={setQ}
          />
        </div>
        {query.isError && !courses ? (
          <div className="border-t p-5">
            <EmptyState
              icon={<BarChart3 />}
              title="Không tải được danh sách khóa học"
              description="Kiểm tra kết nối mạng rồi thử lại."
              action={
                <Button size="m" onClick={() => void query.refetch()}>
                  Thử lại
                </Button>
              }
            />
          </div>
        ) : !courses ? (
          <div className="h-60 animate-pulse bg-subtle" aria-hidden />
        ) : courses.length === 0 ? (
          <p className="border-t px-5 py-10 text-center text-sm text-muted-foreground">
            {q ? 'Không tìm thấy khóa học phù hợp.' : 'Bạn chưa phụ trách khóa học nào.'}
          </p>
        ) : (
          <div className={cn('overflow-x-auto', query.isPlaceholderData && 'opacity-60')}>
            <table className="w-full min-w-[640px] text-sm">
              <thead className="bg-subtle text-left text-[13px] text-muted-foreground">
                <tr>
                  <th className={cn(CELL, 'py-2.5 font-medium')}>Khóa học</th>
                  <th className={cn(CELL, 'py-2.5 font-medium')}>Trạng thái</th>
                  <th className={cn(CELL, 'py-2.5 text-right font-medium')}>Người học</th>
                  <th className={cn(CELL, 'py-2.5 text-right font-medium')}>Hoàn thành</th>
                  <th className={CELL}>
                    <span className="sr-only">Mở báo cáo</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {courses.map((course) => (
                  <tr key={course.id} className="border-t">
                    <td className={cn(CELL, 'font-medium')}>
                      {course.title}
                      <span className="ml-2 text-xs font-normal text-muted-foreground">
                        {course.code}
                      </span>
                    </td>
                    <td className={CELL}>
                      <Pill tone={STATUS_TONE[course.status]}>{STATUS_LABEL[course.status]}</Pill>
                    </td>
                    <td className={cn(CELL, 'text-right')}>{course.learnerCount}</td>
                    <td className={cn(CELL, 'text-right')}>
                      {course.completedPct === null ? '—' : pct(course.completedPct)}
                    </td>
                    <td className={cn(CELL, 'text-right')}>
                      <Button asChild variant="outline" size="s" className="bg-surface">
                        <Link to="/teach/courses/$courseId/report" params={{ courseId: course.id }}>
                          Xem báo cáo
                        </Link>
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {courses && courses.length > 0 ? (
          <div className="px-5 pb-4 [&>nav]:mt-0">
            <Pagination
              page={pager.page}
              pageSize={PAGE_SIZE}
              shown={courses.length}
              totalCount={query.data?.totalCount ?? 0}
              unit="khóa học"
              busy={query.isPlaceholderData}
              onPrevious={pager.page > 1 ? pager.previous : undefined}
              onNext={
                query.data?.page.nextCursor
                  ? () => pager.next(query.data.page.nextCursor ?? '')
                  : undefined
              }
            />
          </div>
        ) : null}
      </section>
    </>
  )
}
