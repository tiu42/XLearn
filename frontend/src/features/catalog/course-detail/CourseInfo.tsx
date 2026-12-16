import type { ReactNode } from 'react'

import { formatDay, LEVEL_LABEL, vnDay } from '@/components/app/course/format'
import { SidebarIcon } from '@/components/app/SidebarIcon'

import type { CourseDetail } from '../api'
import { COMPLETION_LABEL, membership } from './outline'

/** Right column: Figma 318:18066. */
export function CourseInfo({ course }: { course: CourseDetail }) {
  return (
    <div className="flex flex-col gap-4">
      <InfoCard course={course} />
      {course.issuesCertificate ? <CertificateCard course={course} /> : null}
    </div>
  )
}

function Card({ children }: { children: ReactNode }) {
  return <section className="flex flex-col gap-3 rounded-2xl border bg-card p-5">{children}</section>
}

function InfoCard({ course }: { course: CourseDetail }) {
  const { enrollment } = course
  const member = membership(course)
  const assigned = enrollment ? enrollment.type === 'ASSIGNED' : !course.selfEnrollEnabled

  const rows: [string, string][] = [
    ['Cấp độ', LEVEL_LABEL[course.level]],
    ['Giảng viên', course.instructors.map((i) => i.fullName).join(', ') || '—'],
    ['Hình thức tham gia', assigned ? 'Chỉ định' : 'Tự đăng ký'],
  ]
  if (member) {
    rows.push([assigned ? 'Ngày giao' : 'Ngày tham gia', formatDay(vnDay(member.enrolledAt), true)])
  }
  // A removed learner's old due date no longer means anything.
  const noDue = enrollment && !member ? '—' : 'Không có hạn'
  rows.push(['Hạn hoàn thành', member?.dueDate ? formatDay(member.dueDate, true) : noDue])
  rows.push(['Điều kiện hoàn thành', COMPLETION_LABEL[course.completionRule]])
  if (course.publishedAt) {
    const [year, month] = vnDay(course.publishedAt).split('-')
    rows.push(['Cập nhật', `${month}/${year}`])
  }

  return (
    <Card>
      <h2 className="text-base leading-6 font-semibold">Thông tin khóa học</h2>
      <dl className="flex flex-col gap-3 text-[13px] leading-5">
        {rows.map(([label, value]) => (
          <div key={label} className="flex justify-between gap-3">
            <dt className="shrink-0 text-muted-foreground">{label}</dt>
            <dd className="text-right">{value}</dd>
          </div>
        ))}
      </dl>
    </Card>
  )
}

function CertificateCard({ course }: { course: CourseDetail }) {
  const months = course.certificateValidityMonths
  return (
    <Card>
      <div className="flex items-center gap-3">
        <span className="flex size-9 shrink-0 items-center justify-center rounded-[10px] bg-success-subtle text-success">
          <SidebarIcon name="certificate" />
        </span>
        <h2 className="text-base leading-6 font-semibold">Chứng chỉ khi hoàn thành</h2>
      </div>
      <p className="text-[13px] leading-5 text-text-secondary">
        {COMPLETION_LABEL[course.completionRule]} để nhận chứng chỉ,{' '}
        {months ? `hiệu lực ${months} tháng` : 'không giới hạn thời hạn'}.
      </p>
    </Card>
  )
}

/** Tab "Tổng quan" (no Figma frame): full description and what it takes to complete. */
export function CourseOverview({ course }: { course: CourseDetail }) {
  const optional = course.modules.some((m) => m.lessons.some((l) => !l.isRequired))
  return (
    <section className="flex flex-col gap-6 rounded-2xl border bg-card p-5 text-sm leading-[21px]">
      <div className="flex flex-col gap-2">
        <h2 className="text-lg leading-[26px] font-semibold tracking-[-0.18px]">
          Giới thiệu khóa học
        </h2>
        <p className="whitespace-pre-line text-text-secondary">
          {course.description ?? course.shortDescription ?? 'Khóa học chưa có phần giới thiệu.'}
        </p>
      </div>
      <div className="flex flex-col gap-2">
        <h2 className="text-lg leading-[26px] font-semibold tracking-[-0.18px]">
          Điều kiện hoàn thành
        </h2>
        <p className="text-text-secondary">
          {COMPLETION_LABEL[course.completionRule]}.
          {optional ? ' Bài tùy chọn không tính vào tiến độ.' : null}
        </p>
      </div>
    </section>
  )
}
