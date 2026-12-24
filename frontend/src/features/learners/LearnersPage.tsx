import { useId, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { CircleAlert, Megaphone, UserPlus } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { FramePage, ListFrame } from '@/components/app/FramePage'
import { Pagination } from '@/components/app/Pagination'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { FilterButton, FilterGroup, SearchBox } from '@/components/app/course/Toolbar'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Select } from '@/components/ui/select'
import { FormField } from '@/features/auth/FormField'
import { departmentsQuery, type AuthoringCourse } from '@/features/authoring/api'
import { CourseHeader } from '@/features/authoring/CourseHeader'
import { departmentTree } from '@/features/authoring/departments'
import { ApiError } from '@/lib/problem'
import { useCursorPager } from '@/lib/use-cursor-pager'

import {
  courseLearnersQuery,
  courseSummaryQuery,
  LEARNERS_PAGE_SIZE,
  learnersParams,
} from './api'
import { AssignDialog } from './AssignDialog'
import { NotifyDialog } from './NotifyDialog'
import { LearnerTable, LearnerTableSkeleton } from './LearnerTable'
import type { LearnersSearch } from './search'

const TABS = [
  { state: undefined, label: 'Tất cả', count: 'all' },
  { state: 'NOT_STARTED', label: 'Chưa bắt đầu', count: 'notStarted' },
  { state: 'IN_PROGRESS', label: 'Đang học', count: 'inProgress' },
  { state: 'OVERDUE', label: 'Quá hạn', count: 'overdue' },
  { state: 'COMPLETED', label: 'Hoàn thành', count: 'completed' },
  { state: 'REMOVED', label: 'Đã gỡ', count: 'removed' },
] as const

const TYPES = [
  { value: 'ASSIGNED', label: 'Chỉ định' },
  { value: 'SELF', label: 'Tự đăng ký' },
] as const

type Props = {
  courseId: string
  search: LearnersSearch
  onSearchChange: (patch: Partial<LearnersSearch>) => void
}

/** Người học of a course (UC-15 step 7). Figma 339:15859, 339:18423. */
export function LearnersPage(props: Props) {
  const query = useQuery(courseSummaryQuery(props.courseId))
  if (query.data) return <Learners {...props} course={query.data} />
  if (!query.isError) return <LearnerTableSkeleton />
  const missing = query.error instanceof ApiError && [400, 404].includes(query.error.status)
  return missing ? (
    <EmptyState
      title="Không tìm thấy khóa học"
      description="Khóa học không tồn tại, đã bị xóa hoặc bạn không phụ trách khóa này."
      action={
        <Button asChild size="m">
          <Link to="/teach/courses">Khóa học của tôi</Link>
        </Button>
      }
    />
  ) : (
    <EmptyState
      title="Không tải được khóa học"
      description="Kiểm tra kết nối mạng rồi thử lại."
      action={
        <Button size="m" onClick={() => void query.refetch()}>
          Thử lại
        </Button>
      }
    />
  )
}

function Learners({
  course,
  courseId,
  search,
  onSearchChange,
}: Props & { course: AuthoringCourse }) {
  const [assigning, setAssigning] = useState(false)
  const [notifying, setNotifying] = useState(false)
  const pager = useCursorPager(JSON.stringify(search))
  const query = useQuery(courseLearnersQuery(courseId, learnersParams(search, pager.cursor)))
  const departmentId = useId()
  const departments = useQuery(departmentsQuery)
  const learners = query.data?.items
  const published = course.status === 'PUBLISHED'
  /** Assigning and changing enrolments is the owner's (22/12/2026). */
  const owner = course.myRole === 'OWNER'
  const filtered = Boolean(search.q || search.state || search.department || search.type)
  const buttons = (
    <>
      {/* Owner and invited instructors alike: telling learners is not a training decision. */}
      <Button
        variant="outline"
        size="m"
        className="bg-surface"
        disabled={!published}
        onClick={() => setNotifying(true)}
      >
        <Megaphone aria-hidden />
        Gửi thông báo
      </Button>
      {owner ? (
        <Button size="m" disabled={!published} onClick={() => setAssigning(true)}>
          <UserPlus aria-hidden />
          Thêm người học
        </Button>
      ) : null}
    </>
  )

  let results
  let footer
  if (query.isError && !learners) {
    results = (
      <div className="p-5">
        <EmptyState
          title="Không tải được danh sách người học"
          description="Kiểm tra kết nối mạng rồi thử lại."
          action={
            <Button size="m" onClick={() => void query.refetch()}>
              Thử lại
            </Button>
          }
        />
      </div>
    )
  } else if (!learners) {
    results = <LearnerTableSkeleton />
  } else if (learners.length === 0 && pager.page === 1) {
    results = (
      <div className="p-5">
        {filtered ? (
          <EmptyState
            title="Không có người học phù hợp"
            description="Thử từ khóa khác hoặc bỏ bớt bộ lọc."
            action={
              <Button
                variant="outline"
                size="m"
                className="bg-surface"
                onClick={() =>
                  onSearchChange({
                    q: undefined,
                    state: undefined,
                    department: undefined,
                    type: undefined,
                  })
                }
              >
                Xóa bộ lọc
              </Button>
            }
          />
        ) : (
          <EmptyState
            title="Khóa chưa có người học"
            description={
              published && owner
                ? 'Thêm người học theo người, phòng ban hoặc danh sách Excel.'
                : published
                  ? 'Người học xuất hiện ở đây khi tự đăng ký hoặc được chỉ định.'
                : 'Người học xuất hiện ở đây sau khi khóa được xuất bản.'
            }
            action={published ? buttons : undefined}
          />
        )}
      </div>
    )
  } else {
    const nextCursor = query.data?.page.nextCursor
    results = (
      <LearnerTable
        courseId={courseId}
        learners={learners}
        editable={owner}
        stale={query.isPlaceholderData}
      />
    )
    footer = (
      <Pagination
        page={pager.page}
        pageSize={LEARNERS_PAGE_SIZE}
        shown={learners.length}
        totalCount={query.data?.totalCount ?? 0}
        unit="người học"
        busy={query.isPlaceholderData}
        onPrevious={pager.page > 1 ? pager.previous : undefined}
        onNext={nextCursor ? () => pager.next(nextCursor) : undefined}
      />
    )
  }

  return (
    <FramePage className="min-h-[640px]">
      <CourseHeader course={course}>{buttons}</CourseHeader>
      {published || !owner ? null : (
        <Alert
          variant="warning"
          className="mb-5"
          dismissKey={`course-no-learners:${course.id}:${course.status}`}
        >
          <CircleAlert />
          <AlertDescription className="text-[13px] leading-5">
            {course.status === 'DRAFT'
              ? 'Chưa thể thêm người học: khóa đang là bản nháp, cần xuất bản trước.'
              : 'Chưa thể thêm người học: khóa đang lưu trữ, cần khôi phục trước.'}
          </AlertDescription>
        </Alert>
      )}
      <ListFrame
        label="Danh sách người học"
        scrollKey={`${pager.page}:${JSON.stringify(search)}`}
        footer={footer}
        toolbar={
          <>
            <SearchBox
              value={search.q ?? ''}
              placeholder="Tìm theo tên, email…"
              className="sm:w-[240px]"
              onChange={(q) => onSearchChange({ q: q || undefined })}
            />
            <SegmentedControl
              label="Trạng thái người học"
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
              <FilterButton
                activeCount={[search.department, search.type].filter(Boolean).length}
                onClear={() => onSearchChange({ department: undefined, type: undefined })}
              >
                <FormField id={departmentId} label="Phòng ban">
                  <Select
                    // Drawn again once the departments are there, or the chosen one would not show.
                    key={departments.data ? 'ready' : 'loading'}
                    id={departmentId}
                    value={search.department ?? ''}
                    onChange={(e) => onSearchChange({ department: e.target.value || undefined })}
                  >
                    <option value="">Tất cả phòng ban</option>
                    {departmentTree(departments.data ?? []).map((n) => (
                      <option key={n.department.id} value={n.department.id}>
                        {'– '.repeat(n.depth) + n.department.name}
                      </option>
                    ))}
                  </Select>
                </FormField>
                <FilterGroup
                  label="Loại tham gia"
                  options={[...TYPES]}
                  value={search.type}
                  onChange={(type) => onSearchChange({ type })}
                />
              </FilterButton>
            </div>
          </>
        }
      >
        {results}
      </ListFrame>
      {assigning ? <AssignDialog courseId={courseId} onClose={() => setAssigning(false)} /> : null}
      {notifying ? <NotifyDialog courseId={courseId} onClose={() => setNotifying(false)} /> : null}
    </FramePage>
  )
}
