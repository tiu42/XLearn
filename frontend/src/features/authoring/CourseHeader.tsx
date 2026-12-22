import type { ReactNode } from 'react'
import { Link } from '@tanstack/react-router'
import { CircleAlert } from 'lucide-react'

import { Breadcrumb } from '@/components/app/Breadcrumb'
import { PageHeader } from '@/components/app/PageHeader'
import { Pill } from '@/components/app/course/Pill'
import { Alert, AlertDescription } from '@/components/ui/alert'

import type { AuthoringCourse } from './api'
import { STATUS_LABEL, STATUS_TONE, updatedLabel } from './format'

/** The same on every tab of a course; `children` are the tab's own buttons. */
export function CourseHeader({
  course,
  children,
}: {
  course: AuthoringCourse
  children: ReactNode
}) {
  return (
    <>
      <Breadcrumb
        parent={<Link to="/teach/courses">Khóa học của tôi</Link>}
        current={course.title}
      />
      <div className="flex flex-wrap items-start justify-between gap-x-4">
        <PageHeader
          title={course.title}
          description={
            <span className="mt-2 flex flex-wrap items-center gap-2.5 text-[13px]">
              <Pill tone={STATUS_TONE[course.status]}>{STATUS_LABEL[course.status]}</Pill>
              {course.code} ·{' '}
              {course.learnerCount ? `${course.learnerCount} người học` : 'Chưa có người học'} · Cập
              nhật {updatedLabel(course.updatedAt)}
            </span>
          }
        />
        <div className="mb-6 flex flex-wrap items-center gap-3">{children}</div>
      </div>
      <RequestNotice course={course} />
      {course.status === 'PUBLISHED' &&
      course.hasUnpublishedChanges &&
      course.publishRequest?.status !== 'PENDING' ? (
        <Alert role="note" variant="warning" className="mb-5">
          <CircleAlert />
          <AlertDescription className="text-[13px] leading-5">
            <strong className="block font-semibold">Bạn đang sửa bản nháp</strong>
            Người học vẫn thấy bản đã xuất bản. Bài mới và nội dung vừa sửa chỉ đến người học khi
            khóa được xuất bản lại ở tab Nội dung.
          </AlertDescription>
        </Alert>
      ) : null}
    </>
  )
}

/** The latest request to publish, while it waits or once rejected (22/12/2026). */
function RequestNotice({ course }: { course: AuthoringCourse }) {
  const request = course.publishRequest
  if (request?.status === 'PENDING') {
    const owner = course.myRole === 'OWNER'
    return (
      <Alert role="note" variant="warning" className="mb-5">
        <CircleAlert />
        <AlertDescription className="text-[13px] leading-5">
          <strong className="block font-semibold">
            {owner
              ? `${request.requestedBy.fullName} đề nghị xuất bản khóa học`
              : 'Đang chờ duyệt xuất bản'}
          </strong>
          Gửi lúc {updatedLabel(request.requestedAt)}.{' '}
          {owner
            ? 'Xem nội dung rồi bấm Duyệt và xuất bản hoặc Từ chối ở tab Nội dung.'
            : 'Chương và bài tạm khóa đến khi được duyệt; rút yêu cầu ở tab Nội dung để sửa tiếp.'}
          {request.note ? <span className="mt-1 block italic">“{request.note}”</span> : null}
        </AlertDescription>
      </Alert>
    )
  }
  if (request?.status === 'REJECTED') {
    return (
      <Alert role="note" variant="warning" className="mb-5">
        <CircleAlert />
        <AlertDescription className="text-[13px] leading-5">
          <strong className="block font-semibold">Yêu cầu xuất bản bị từ chối</strong>
          {request.decidedBy ? `${request.decidedBy.fullName}: ` : null}
          {request.decisionNote}
        </AlertDescription>
      </Alert>
    )
  }
  return null
}
