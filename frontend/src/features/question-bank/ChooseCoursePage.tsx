import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'

import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { Pagination } from '@/components/app/Pagination'
import { Pill } from '@/components/app/course/Pill'
import { SearchBox } from '@/components/app/course/Toolbar'
import { Button } from '@/components/ui/button'
import { authoringCoursesQuery } from '@/features/authoring/api'
import { STATUS_LABEL, STATUS_TONE } from '@/features/authoring/format'
import { useCursorPager } from '@/lib/use-cursor-pager'

import { QuestionTableSkeleton } from './QuestionTable'

const PAGE_SIZE = 10

/** The bank lives in each course (Figma): the sidebar leads here to pick one. */
export function ChooseCoursePage() {
  const [q, setQ] = useState('')
  const pager = useCursorPager(q)
  const query = useQuery(
    authoringCoursesQuery({ q: q || undefined, limit: PAGE_SIZE, cursor: pager.cursor }),
  )
  const courses = query.data?.items
  const nextCursor = query.data?.page.nextCursor
  return (
    <>
      <PageHeader
        title="Ngân hàng câu hỏi"
        description="Mỗi khóa học có ngân hàng câu hỏi riêng. Chọn một khóa để mở."
      />
      <section aria-label="Chọn khóa học" className="overflow-hidden rounded-2xl border bg-card">
        <div className="px-5 py-4">
          <SearchBox value={q} placeholder="Tìm khóa học…" onChange={setQ} />
        </div>
        {query.isError && !courses ? (
          <div className="border-t p-5">
            <EmptyState
              title="Không tải được khóa học"
              description="Kiểm tra kết nối mạng rồi thử lại."
              action={
                <Button size="m" onClick={() => void query.refetch()}>
                  Thử lại
                </Button>
              }
            />
          </div>
        ) : !courses ? (
          <QuestionTableSkeleton />
        ) : courses.length === 0 && pager.page === 1 ? (
          <div className="border-t p-5">
            <EmptyState
              title={q ? 'Không có khóa học phù hợp' : 'Bạn chưa phụ trách khóa học nào'}
              description={
                q ? 'Thử từ khóa khác.' : 'Tạo khóa học trước rồi soạn câu hỏi trong khóa.'
              }
            />
          </div>
        ) : (
          <>
            <ul className="divide-y border-t">
              {courses.map((course) => (
                <li key={course.id}>
                  <Link
                    to="/teach/courses/$courseId/questions"
                    params={{ courseId: course.id }}
                    className="flex items-center justify-between gap-4 px-5 py-3.5 text-sm outline-none hover:bg-subtle focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset"
                  >
                    <span className="min-w-0">
                      <span className="block font-medium wrap-anywhere">{course.title}</span>
                      <span className="text-[13px] text-muted-foreground">{course.code}</span>
                    </span>
                    <Pill tone={STATUS_TONE[course.status]}>{STATUS_LABEL[course.status]}</Pill>
                  </Link>
                </li>
              ))}
            </ul>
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
        )}
      </section>
    </>
  )
}
