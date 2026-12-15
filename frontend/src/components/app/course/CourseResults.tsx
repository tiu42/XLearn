import type { ReactNode } from 'react'

import { EmptyState } from '@/components/app/EmptyState'
import { Pagination } from '@/components/app/Pagination'
import { Button } from '@/components/ui/button'
import type { CursorPager } from '@/lib/use-cursor-pager'

import { CourseItems, CourseItemsSkeleton, type CourseItem } from './CourseItems'
import { PAGE_SIZE, type CourseView } from './view'

type CourseResultsProps = {
  view: CourseView
  pager: CursorPager
  query: { isError: boolean; isPlaceholderData: boolean; refetch: () => unknown }
  /** undefined while loading. */
  items: CourseItem[] | undefined
  totalCount: number
  nextCursor: string | null | undefined
  empty: ReactNode
}

/** The loading, error, empty and loaded states of a course list (5.10). */
export function CourseResults({
  view,
  pager,
  query,
  items,
  totalCount,
  nextCursor,
  empty,
}: CourseResultsProps) {
  // After a failed background refresh the list already on screen stays.
  if (query.isError && !items) {
    return (
      <EmptyState
        title="Không tải được danh sách khóa học"
        description="Kiểm tra kết nối mạng rồi thử lại."
        action={
          <Button size="m" onClick={() => void query.refetch()}>
            Thử lại
          </Button>
        }
      />
    )
  }
  if (!items) return <CourseItemsSkeleton view={view} />
  if (items.length === 0 && pager.page === 1) return empty

  return (
    <>
      <CourseItems items={items} view={view} stale={query.isPlaceholderData} />
      <Pagination
        page={pager.page}
        pageSize={PAGE_SIZE}
        shown={items.length}
        totalCount={totalCount}
        unit="khóa học"
        busy={query.isPlaceholderData}
        onPrevious={pager.page > 1 ? pager.previous : undefined}
        onNext={nextCursor ? () => pager.next(nextCursor) : undefined}
      />
    </>
  )
}
