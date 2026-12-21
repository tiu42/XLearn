import type { ReactNode } from 'react'
import { Link } from '@tanstack/react-router'
import { ArrowRight } from 'lucide-react'

import { formatDay, formatDuration, vnDay } from '@/components/app/course/format'
import { ProgressBar } from '@/components/app/course/ProgressBar'
import { Button } from '@/components/ui/button'
import { errorMessage } from '@/lib/problem'
import { cn } from '@/lib/utils'

import { useEnroll, type CourseDetail } from '../api'
import { hasStarted, lessonLabels, membership } from './outline'

/** Join, continue, or the notice that the learner was removed (Figma 318:18032, 318:18138, 363:21620). */
export function ActionPanel({
  course,
  preview,
}: {
  course: CourseDetail
  preview?: boolean
}) {
  const { enrollment } = course
  if (membership(course)) return <ProgressPanel course={course} />
  if (!enrollment) return <JoinPanel course={course} preview={preview} />
  return (
    <Panel title="Bạn đã bị gỡ khỏi khóa này" tone="warning">
      <p className="text-[13px] leading-5 text-text-secondary">
        {enrollment.removedAt ? `Gỡ ngày ${formatDay(vnDay(enrollment.removedAt), true)}. ` : null}
        Liên hệ giảng viên phụ trách để được thêm lại.
      </p>
    </Panel>
  )
}

function Panel({
  title,
  tone,
  children,
}: {
  title: string
  tone?: 'warning'
  children: ReactNode
}) {
  return (
    <div
      className={cn(
        'flex flex-col gap-3 rounded-xl p-5',
        tone === 'warning' ? 'bg-warning-subtle' : 'bg-background',
      )}
    >
      <h2 className="text-xs leading-4 font-semibold tracking-[0.48px] text-muted-foreground uppercase">
        {title}
      </h2>
      {children}
    </div>
  )
}

function Stat({ value, unit }: { value: string | number; unit: string }) {
  return (
    <p className="-mt-2 flex items-baseline gap-2">
      <span className="text-[26px] leading-[34px] font-bold tracking-[-0.52px]">{value}</span>
      <span className="text-[13px] leading-5 text-muted-foreground">{unit}</span>
    </p>
  )
}

function ProgressPanel({ course }: { course: CourseDetail }) {
  const member = membership(course)
  if (!member) return null
  const completed = member.status === 'COMPLETED'
  const allLessonsDone =
    course.lessonCount > 0 && member.completedLessonCount === course.lessonCount
  const resume = member.resumeLessonId

  let action = 'Bắt đầu học'
  if (completed || allLessonsDone) action = 'Xem lại khóa học'
  else if (resume && hasStarted(course)) {
    action = `Tiếp tục học · ${lessonLabels(course).get(resume)}`
  }

  return (
    <Panel title="Tiến độ của bạn">
      <Stat value={`${member.completedLessonCount}/${course.lessonCount}`} unit="bài đã hoàn thành" />
      <ProgressBar
        label="Tiến độ khóa học"
        pct={member.progressPct}
        tone={completed ? 'success' : member.dueState === 'OVERDUE' ? 'warning' : 'brand'}
        trackClassName="bg-border"
      />
      {!completed && allLessonsDone && course.completionRule !== 'ALL_LESSONS' ? (
        <p className="text-[13px] leading-5 text-text-secondary">
          Bạn đã học hết bài. Đạt kỳ thi cuối khóa để hoàn thành khóa học.
        </p>
      ) : null}
      {resume ? (
        <Button asChild size="m">
          <Link to="/learn/$slug/lessons/$lessonId" params={{ slug: course.slug, lessonId: resume }}>
            {action}
            <ArrowRight />
          </Link>
        </Button>
      ) : null}
    </Panel>
  )
}

/** UC-04: joining needs no approval. The page then shows the progress panel instead. */
function JoinPanel({ course, preview }: { course: CourseDetail; preview?: boolean }) {
  const enroll = useEnroll(course)
  return (
    <Panel title="Bạn chưa tham gia khóa này">
      <Stat
        value={course.lessonCount}
        unit={
          course.estimatedMinutes
            ? `bài học · khoảng ${formatDuration(course.estimatedMinutes)}`
            : 'bài học'
        }
      />
      {enroll.isError ? (
        <p role="alert" className="text-[13px] leading-5 text-primary-700">
          {errorMessage(enroll.error)}
        </p>
      ) : null}
      {course.canSelfEnroll ? (
        <Button size="m" disabled={preview || enroll.isPending} onClick={() => enroll.mutate()}>
          {enroll.isPending ? 'Đang tham gia…' : 'Tham gia khóa học'}
        </Button>
      ) : null}
    </Panel>
  )
}
