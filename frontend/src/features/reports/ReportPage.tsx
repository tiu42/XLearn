import { useId } from 'react'
import { useQuery } from '@tanstack/react-query'

import { FilterMenu } from '@/components/app/FilterMenu'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { departmentsQuery } from '@/features/authoring/api'
import { CourseHeader } from '@/features/authoring/CourseHeader'
import { CourseTabs } from '@/features/authoring/CourseTabs'
import { departmentTree } from '@/features/authoring/departments'

import { downloadCourseReport } from './api'
import { ComplianceTab } from './ComplianceTab'
import { CourseGate } from './CourseGate'
import { ExportButton } from './ExportButton'
import { OverviewTab } from './OverviewTab'
import type { ReportSearch } from './search'

type Props = {
  courseId: string
  search: ReportSearch
  onSearchChange: (patch: Partial<ReportSearch>) => void
}

const VIEWS = [
  { value: undefined, label: 'Tổng quan', content: 'Tổng quan' },
  { value: 'compliance' as const, label: 'Tuân thủ', content: 'Tuân thủ' },
]

const TYPES = [
  { value: 'ASSIGNED', label: 'Chỉ định' },
  { value: 'SELF', label: 'Tự đăng ký' },
] as const

/**
 * Báo cáo of a course (UC-21). Figma 351:19203 (Tổng quan) and 351:19651 (Tuân thủ); the
 * course is the page's, so the filters have no course menu. Learner detail: from a row.
 */
export function ReportPage({ courseId, search, onSearchChange }: Props) {
  return (
    <CourseGate courseId={courseId}>
      {(course) => (
        <>
          <CourseHeader course={course}>
            <ExportButton onExport={() => downloadCourseReport(courseId, search)} />
          </CourseHeader>
          <CourseTabs courseId={courseId} learnerCount={course.learnerCount} />
          <div className="mb-5 flex flex-wrap items-center gap-3">
            <SegmentedControl
              label="Loại báo cáo"
              options={VIEWS}
              value={search.tab}
              onChange={(tab) => onSearchChange({ tab, state: undefined, page: undefined })}
              itemClassName="px-3.5 text-sm font-medium aria-pressed:font-semibold"
            />
            <Filters search={search} onSearchChange={onSearchChange} />
          </div>
          {search.tab === 'compliance' ? (
            <ComplianceTab
              courseId={courseId}
              search={search}
              published={course.status === 'PUBLISHED'}
              onSearchChange={onSearchChange}
            />
          ) : (
            <OverviewTab courseId={courseId} search={search} />
          )}
        </>
      )}
    </CourseGate>
  )
}

function Filters({ search, onSearchChange }: Omit<Props, 'courseId'>) {
  const uid = useId()
  const departments = useQuery(departmentsQuery)
  const set = (patch: Partial<ReportSearch>) => onSearchChange({ ...patch, page: undefined })
  const filtered = Boolean(search.department || search.type || search.from || search.to)
  return (
    <div className="ml-auto flex flex-wrap items-center gap-3">
      <FilterMenu
        label="Phòng ban"
        options={departmentTree(departments.data ?? []).map((n) => ({
          value: n.department.id,
          label: '– '.repeat(n.depth) + n.department.name,
        }))}
        value={search.department}
        onChange={(department) => set({ department })}
      />
      {search.tab === 'compliance' ? null : (
        <FilterMenu
          label="Loại tham gia"
          options={[...TYPES]}
          value={search.type}
          onChange={(type) => set({ type })}
        />
      )}
      <span className="flex items-center gap-1.5 text-sm text-text-secondary">
        <label htmlFor={`${uid}-from`}>Tham gia từ</label>
        <Input
          id={`${uid}-from`}
          type="date"
          className="h-9 w-[150px] bg-surface"
          value={search.from ?? ''}
          max={search.to}
          onChange={(e) => set({ from: e.target.value || undefined })}
        />
        <label htmlFor={`${uid}-to`}>đến</label>
        <Input
          id={`${uid}-to`}
          type="date"
          className="h-9 w-[150px] bg-surface"
          value={search.to ?? ''}
          min={search.from}
          onChange={(e) => set({ to: e.target.value || undefined })}
        />
      </span>
      {filtered ? (
        <Button
          variant="ghost"
          size="s"
          onClick={() =>
            set({ department: undefined, type: undefined, from: undefined, to: undefined })
          }
        >
          Xóa bộ lọc
        </Button>
      ) : null}
    </div>
  )
}
