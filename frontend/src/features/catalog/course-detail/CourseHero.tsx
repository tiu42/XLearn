import type { ReactNode } from 'react'
import { Clock, UserRound } from 'lucide-react'

import coverPlaceholder from '@/assets/course/cover-placeholder.png'
import { BookIcon } from '@/components/app/BookIcon'
import { formatDay, formatDuration, LEVEL_LABEL, vnDay } from '@/components/app/course/format'
import { Pill } from '@/components/app/course/Pill'
import { cn } from '@/lib/utils'

import type { CourseDetail } from '../api'
import { ActionPanel } from './ActionPanel'
import { lessonCountText, membership } from './outline'

/** Calendar days from today to `day` (both in Vietnam); negative when past. */
function daysUntil(day: string): number {
  return Math.round((Date.parse(day) - Date.parse(vnDay(new Date()))) / 86_400_000)
}

/** The due date once joined, else how one gets into the course. */
function accessNote(course: CourseDetail): { text: string; tone: string } | null {
  const member = membership(course)
  if (!member) {
    if (!course.selfEnrollEnabled) {
      return { text: 'Khóa chỉ định · không mở tự đăng ký', tone: 'text-warning' }
    }
    // Open to others, but a removed learner cannot join again (UC-04 1a).
    if (course.enrollment) return null
    const scope = course.selfEnrollScope === 'COMPANY' ? 'cho toàn công ty' : 'theo phòng ban'
    return { text: `Tự đăng ký · mở ${scope}`, tone: 'text-warning' }
  }
  if (!member.dueDate) return null
  const due = `Hạn ${formatDay(member.dueDate)}`
  if (member.status === 'COMPLETED') return { text: due, tone: '' }
  const days = daysUntil(member.dueDate)
  if (days < 0) {
    return { text: `${due} · quá hạn ${-days} ngày`, tone: 'font-medium text-primary-700' }
  }
  return {
    text: `${due} · ${days === 0 ? 'hết hạn hôm nay' : `còn ${days} ngày`}`,
    tone: 'text-warning',
  }
}

/** Figma 318:18006, 318:18113, 363:21595. */
export function CourseHero({
  course,
  preview,
}: {
  course: CourseDetail
  preview?: boolean
}) {
  const note = accessNote(course)
  const [owner, ...others] = course.instructors
  return (
    <section className="overflow-hidden rounded-2xl border bg-card">
      <img
        src={course.coverUrl ?? coverPlaceholder}
        alt=""
        className="h-[200px] w-full object-cover object-[50%_37%] xl:h-[300px]"
      />
      <div className="flex flex-col gap-6 p-6 xl:flex-row xl:items-center xl:gap-8">
        <div className="flex min-w-0 flex-1 flex-col gap-3">
          <div className="flex flex-wrap gap-2">
            <Pill>{LEVEL_LABEL[course.level]}</Pill>
            {membership(course)?.type === 'ASSIGNED' ? <Pill tone="brand">Chỉ định</Pill> : null}
          </div>
          <div className="flex flex-col gap-2">
            <h1 className="text-[28px] leading-9 font-semibold tracking-[-0.56px]">
              {course.title}
            </h1>
            {course.shortDescription ? (
              <p className="max-w-[640px] text-[15px] leading-6 text-text-secondary">
                {course.shortDescription}
              </p>
            ) : null}
          </div>
          <ul className="flex flex-wrap gap-x-5 gap-y-2 text-[13px] leading-5 text-text-secondary [&_svg]:size-4 [&_svg]:shrink-0">
            {course.estimatedMinutes ? (
              <Meta icon={<Clock />}>{formatDuration(course.estimatedMinutes)}</Meta>
            ) : null}
            <Meta icon={<BookIcon />}>{lessonCountText(course)}</Meta>
            {owner ? (
              <Meta icon={<UserRound />}>
                {owner.fullName}
                {others.length ? ` +${others.length}` : null}
                {owner.departmentName ? ` · ${owner.departmentName}` : null}
              </Meta>
            ) : null}
            {note ? (
              <Meta icon={<Clock />} className={note.tone}>
                {note.text}
              </Meta>
            ) : null}
          </ul>
        </div>
        <div className="shrink-0 xl:w-[340px]">
          <ActionPanel course={course} preview={preview} />
        </div>
      </div>
    </section>
  )
}

function Meta({
  icon,
  className,
  children,
}: {
  icon: ReactNode
  className?: string
  children: ReactNode
}) {
  return (
    <li className={cn('flex items-center gap-1.5', className)}>
      {icon}
      <span>{children}</span>
    </li>
  )
}
