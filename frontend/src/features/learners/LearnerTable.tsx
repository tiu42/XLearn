import type { ReactNode } from 'react'
import { Link } from '@tanstack/react-router'

import { STICKY_HEAD } from '@/components/app/FramePage'
import { Person } from '@/components/app/Person'
import { formatDay, vnDay } from '@/components/app/course/format'
import { Pill } from '@/components/app/course/Pill'
import { ProgressBar } from '@/components/app/course/ProgressBar'
import { cn } from '@/lib/utils'

import type { CourseLearner } from './api'
import { LearnerActions } from './LearnerActions'

const HEAD = 'px-3 py-2.5 text-left text-xs font-medium text-muted-foreground first:pl-5 last:pr-5'
const CELL = 'px-3 py-3 align-middle text-sm leading-[21px] first:pl-5 last:pr-5'

/** Whole days from today to `day`, both in Vietnam; negative once past. */
function daysUntil(day: string): number {
  return Math.round((Date.parse(day) - Date.parse(vnDay(new Date()))) / 86_400_000)
}

function Due({ learner }: { learner: CourseLearner }) {
  const { dueDate, completedAt, dueState } = learner
  let caption: ReactNode
  if (completedAt) caption = `Xong ${formatDay(vnDay(completedAt))}`
  else if (!dueDate) caption = 'Không có hạn'
  else if (learner.status === 'ACTIVE') {
    const days = daysUntil(dueDate)
    caption = days < 0 ? `Quá hạn ${-days} ngày` : days === 0 ? 'Hôm nay' : `Còn ${days} ngày`
  }
  return (
    <>
      {dueDate ? formatDay(dueDate, true) : '—'}
      <span
        className={cn(
          'block text-[13px] leading-5 text-muted-foreground',
          dueState === 'OVERDUE' && 'text-primary-700',
          dueState === 'DUE_SOON' && 'text-warning',
        )}
      >
        {caption}
      </span>
    </>
  )
}

function Status({ learner }: { learner: CourseLearner }) {
  if (learner.status === 'REMOVED') {
    return (
      <>
        <Pill>Đã gỡ</Pill>
        <span
          title={learner.removedReason ?? undefined}
          className="mt-1 line-clamp-2 text-xs leading-[18px] wrap-anywhere text-muted-foreground"
        >
          {learner.removedAt ? `${formatDay(vnDay(learner.removedAt))} · ` : ''}
          {learner.removedReason}
        </span>
      </>
    )
  }
  if (learner.status === 'COMPLETED') return <Pill tone="success">Hoàn thành</Pill>
  return learner.dueState === 'OVERDUE' ? (
    <Pill tone="warning">Quá hạn</Pill>
  ) : (
    <Pill>{learner.notStarted ? 'Chưa bắt đầu' : 'Đang học'}</Pill>
  )
}

/** Figma 339:15859, without its row checkboxes; the frame around it scrolls both ways. */
export function LearnerTable({
  courseId,
  learners,
  editable,
  stale,
}: {
  courseId: string
  learners: CourseLearner[]
  /** The owner: changes due dates and removes people. */
  editable: boolean
  stale?: boolean
}) {
  return (
    <table
      aria-busy={stale}
      className={cn('w-full min-w-[980px]', stale && 'opacity-60 transition-opacity')}
    >
      <thead className={STICKY_HEAD}>
        <tr>
          <th className={HEAD}>Người học</th>
          <th className={cn(HEAD, 'w-[190px]')}>Phòng ban</th>
          <th className={cn(HEAD, 'w-[116px]')}>Loại tham gia</th>
          <th className={cn(HEAD, 'w-[160px]')}>Tiến độ</th>
          <th className={cn(HEAD, 'w-[130px]')}>Hạn hoàn thành</th>
          <th className={cn(HEAD, 'w-[150px]')}>Trạng thái</th>
          <th className={cn(HEAD, 'w-[64px]')}>
            <span className="sr-only">Thao tác</span>
          </th>
        </tr>
      </thead>
      <tbody>
        {learners.map((learner) => (
          <tr
            key={learner.enrollmentId}
            className={cn('border-t', learner.dueState === 'OVERDUE' && 'bg-brand-subtle')}
          >
            <td className={cn(CELL, 'max-w-0')}>
              <Link
                to="/teach/courses/$courseId/learners/$userId"
                params={{ courseId, userId: learner.userId }}
                className="block scroll-mt-14 rounded-lg outline-none hover:text-primary-700 focus-visible:ring-3 focus-visible:ring-ring/50"
              >
                <Person name={learner.fullName}>{learner.email}</Person>
              </Link>
            </td>
            <td className={CELL}>{learner.departmentName ?? '—'}</td>
            <td className={CELL}>
              <Pill tone={learner.type === 'ASSIGNED' ? 'brand' : 'neutral'}>
                {learner.type === 'ASSIGNED' ? 'Chỉ định' : 'Tự đăng ký'}
              </Pill>
            </td>
            <td className={CELL}>
              <ProgressBar
                label={`Tiến độ của ${learner.fullName}`}
                pct={learner.progressPct}
                tone={
                  learner.status === 'COMPLETED'
                    ? 'success'
                    : learner.dueState === 'OVERDUE'
                      ? 'warning'
                      : 'brand'
                }
              />
            </td>
            <td className={CELL}>
              <Due learner={learner} />
            </td>
            <td className={CELL}>
              <Status learner={learner} />
            </td>
            <td className={cn(CELL, 'text-right')}>
              {learner.status === 'REMOVED' || !editable ? null : (
                <LearnerActions courseId={courseId} learner={learner} />
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

/** 5.10: nothing at all during the first 300 ms. */
export function LearnerTableSkeleton() {
  return (
    <div
      role="status"
      aria-label="Đang tải người học"
      className="flex animate-in flex-col gap-3 p-5 delay-300 fill-mode-both fade-in-0"
    >
      {Array.from({ length: 5 }, (_, i) => (
        <div key={i} className="h-12 animate-pulse rounded-lg bg-subtle" />
      ))}
    </div>
  )
}
