import { useState, type ReactNode } from 'react'
import { Link } from '@tanstack/react-router'

import coverPlaceholder from '@/assets/course/cover-placeholder.png'
import { Pill } from '@/components/app/course/Pill'
import { ProgressBar } from '@/components/app/course/ProgressBar'
import { cn } from '@/lib/utils'

import type { AuthoringCourseRow } from './api'
import { CourseActionsMenu } from './CourseActionsMenu'
import { SavedCoursePreview } from './CoursePreview'
import { STATUS_LABEL, STATUS_TONE, updatedLabel } from './format'

const HEAD = 'px-3 py-2.5 text-left text-xs font-medium text-muted-foreground first:pl-5 last:pr-5'
const CELL = 'px-3 py-3.5 align-middle first:pl-5 last:pr-5'

function Caption({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <span className={cn('block text-xs leading-[18px] text-muted-foreground', className)}>
      {children}
    </span>
  )
}

function learnersCaption({ learnerCount, assignedCount }: AuthoringCourseRow): string {
  if (assignedCount === learnerCount) return 'Toàn bộ chỉ định'
  return assignedCount === 0 ? 'Toàn bộ tự đăng ký' : `${assignedCount} chỉ định`
}

function Row({ course, manager }: { course: AuthoringCourseRow; manager: boolean }) {
  const [previewing, setPreviewing] = useState(false)
  // Covers the row, so the whole row opens the course with one link to tab to.
  const cover =
    'line-clamp-2 text-left text-sm leading-[21px] font-semibold break-words outline-none after:absolute after:inset-0 focus-visible:after:ring-3 focus-visible:after:ring-ring/50 focus-visible:after:ring-inset'
  return (
    <tr className="relative border-t transition-colors hover:bg-muted/50">
      <td className={CELL}>
        <div className="flex items-center gap-3">
          <img
            src={course.coverUrl ?? coverPlaceholder}
            alt=""
            loading="lazy"
            className="h-9 w-16 shrink-0 rounded-md object-cover"
          />
          <div className="min-w-0">
            {course.myRole ? (
              <Link
                to="/teach/courses/$courseId/edit"
                params={{ courseId: course.id }}
                className={cover}
              >
                {course.title}
              </Link>
            ) : (
              // Not taught by the user: only to be looked at.
              <button type="button" className={cover} onClick={() => setPreviewing(true)}>
                {course.title}
              </button>
            )}
            {previewing ? (
              <SavedCoursePreview
                course={course}
                editable={false}
                onBack={() => setPreviewing(false)}
              />
            ) : null}
            <Caption>
              {course.code} · {course.categoryName} · {course.lessonCount} bài
              {course.myRole === 'INSTRUCTOR' ? ' · Được mời' : null}
            </Caption>
          </div>
        </div>
      </td>
      <td className={CELL}>
        <Pill tone={course.selfEnrollEnabled ? 'success' : 'neutral'}>
          {course.selfEnrollEnabled ? 'Bật' : 'Tắt'}
        </Pill>
      </td>
      <td className={CELL}>
        {course.learnerCount > 0 ? (
          <>
            <span className="text-sm font-semibold">{course.learnerCount}</span>
            <Caption>{learnersCaption(course)}</Caption>
          </>
        ) : (
          <>
            <span className="text-sm text-muted-foreground">—</span>
            <Caption>Chưa có người học</Caption>
          </>
        )}
      </td>
      <td className={CELL}>
        {course.completedPct === null ? (
          <span className="text-sm text-muted-foreground">—</span>
        ) : (
          <ProgressBar
            label={`Tỉ lệ hoàn thành khóa ${course.title}`}
            pct={course.completedPct}
            tone={course.completedPct >= 100 ? 'success' : 'brand'}
          />
        )}
      </td>
      <td className={CELL}>
        <Pill tone={STATUS_TONE[course.status]}>{STATUS_LABEL[course.status]}</Pill>
        {course.awaitingApproval ? (
          <Caption className="mt-1 text-warning">Chờ duyệt</Caption>
        ) : course.hasUnpublishedChanges && course.status === 'PUBLISHED' ? (
          <Caption className="mt-1 text-warning">Có bản nháp</Caption>
        ) : null}
      </td>
      <td className={cn(CELL, 'text-[13px] whitespace-nowrap text-text-secondary')}>
        <time dateTime={course.updatedAt}>{updatedLabel(course.updatedAt)}</time>
      </td>
      <td className={cn(CELL, 'text-right')}>
        {/* Above the link that covers the row. */}
        <CourseActionsMenu
          course={{ ...course, editable: course.myRole !== null }}
          canDelete={course.learnerCount === 0}
          owner={course.myRole === 'OWNER'}
          canDuplicate={manager}
          withPreview
          className="relative z-10"
        />
      </td>
    </tr>
  )
}

/** Figma 346:18519, the table. Scrolls sideways when the page is narrower than it. */
export function CourseTable({
  courses,
  manager,
  stale,
}: {
  courses: AuthoringCourseRow[]
  /** A training manager: may duplicate any course they see. */
  manager: boolean
  stale?: boolean
}) {
  return (
    <div className="overflow-x-auto">
      <table
        aria-busy={stale}
        className={cn('w-full min-w-[940px]', stale && 'opacity-60 transition-opacity')}
      >
        <thead className="bg-subtle">
          <tr>
            <th className={HEAD}>Khóa học</th>
            <th className={cn(HEAD, 'w-[104px]')}>Tự đăng ký</th>
            <th className={cn(HEAD, 'w-[150px]')}>Người học</th>
            <th className={cn(HEAD, 'w-[160px]')}>Hoàn thành</th>
            <th className={cn(HEAD, 'w-[130px]')}>Trạng thái</th>
            <th className={cn(HEAD, 'w-[96px]')}>Cập nhật</th>
            <th className={cn(HEAD, 'w-[68px]')}>
              <span className="sr-only">Thao tác</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {courses.map((course) => (
            <Row key={course.id} course={course} manager={manager} />
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** 5.10: nothing at all during the first 300 ms. */
export function CourseTableSkeleton() {
  return (
    <div
      role="status"
      aria-label="Đang tải danh sách khóa học"
      className="flex animate-in flex-col gap-3 border-t p-5 delay-300 fill-mode-both fade-in-0"
    >
      {Array.from({ length: 5 }, (_, i) => (
        <div key={i} className="h-12 animate-pulse rounded-lg bg-subtle" />
      ))}
    </div>
  )
}
