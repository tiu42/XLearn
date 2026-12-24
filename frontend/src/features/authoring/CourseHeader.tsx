import type { ReactNode } from 'react'
import { Link } from '@tanstack/react-router'
import { CircleAlert, CircleCheck } from 'lucide-react'

import { Breadcrumb } from '@/components/app/Breadcrumb'
import { PageHeader } from '@/components/app/PageHeader'
import { PAGE_TAB, PageTabs, SavedNotice } from '@/components/app/PageTabs'
import { Pill } from '@/components/app/course/Pill'
import { Alert, AlertDescription } from '@/components/ui/alert'

import type { AuthoringCourse } from './api'
import { STATUS_LABEL, STATUS_TONE, updatedLabel } from './format'

/** The same on every tab of a course; `children` are the tab's own buttons, beside the tabs. */
export function CourseHeader({
  course,
  notice,
  children,
}: {
  course: AuthoringCourse
  /** What has just been done. */
  notice?: string | null
  children?: ReactNode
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
          tag={<Pill tone={STATUS_TONE[course.status]}>{STATUS_LABEL[course.status]}</Pill>}
        />
        <SavedNotice icon={<CircleCheck aria-hidden className="size-4" />}>{notice}</SavedNotice>
      </div>
      <CourseTabs courseId={course.id} learnerCount={course.learnerCount} actions={children} />
      <RequestNotice course={course} />
      {course.status === 'PUBLISHED' &&
      course.hasUnpublishedChanges &&
      course.publishRequest?.status !== 'PENDING' ? (
        <Alert
          role="note"
          variant="warning"
          className="mb-5"
          // Changes made after the next publishing are told again.
          dismissKey={`course-draft:${course.id}:${course.publishedAt}`}
        >
          <CircleAlert />
          <AlertDescription className="text-[13px] leading-5">
            <strong className="block font-semibold">Bạn đang sửa bản nháp</strong>
            Người học vẫn thấy bản đã xuất bản.{' '}
            {course.myRole === 'OWNER'
              ? 'Bấm Xuất bản lại ở tab Thông tin hoặc Nội dung để đưa mọi thay đổi của khóa đến họ.'
              : 'Bấm Gửi duyệt ở tab Thông tin hoặc Nội dung để gửi mọi thay đổi của khóa cho quản lý đào tạo.'}
          </AlertDescription>
        </Alert>
      ) : null}
    </>
  )
}

/** The pages of a course (Figma 339:15859), and its report (UC-21). */
export function CourseTabs({
  courseId,
  learnerCount,
  actions,
}: {
  courseId: string
  learnerCount: number | undefined
  actions?: ReactNode
}) {
  const params = { courseId }
  return (
    <PageTabs label="Các trang của khóa học" actions={actions}>
      <Link to="/teach/courses/$courseId/edit" params={params} className={PAGE_TAB}>
        Thông tin
      </Link>
      <Link to="/teach/courses/$courseId/content" params={params} className={PAGE_TAB}>
        Nội dung
      </Link>
      <Link to="/teach/courses/$courseId/questions" params={params} className={PAGE_TAB}>
        Ngân hàng câu hỏi
      </Link>
      <Link to="/teach/courses/$courseId/learners" params={params} className={PAGE_TAB}>
        Người học
        <span className="text-xs font-medium text-muted-foreground">{learnerCount}</span>
      </Link>
      <Link to="/teach/courses/$courseId/report" params={params} className={PAGE_TAB}>
        Báo cáo
      </Link>
    </PageTabs>
  )
}

/** The latest request to publish, while it waits or once rejected (22/12/2026). */
function RequestNotice({ course }: { course: AuthoringCourse }) {
  const request = course.publishRequest
  if (request?.status === 'PENDING') {
    const owner = course.myRole === 'OWNER'
    return (
      <Alert
        role="note"
        variant="warning"
        className="mb-5"
        dismissKey={`publish-request:${request.id}:${request.status}`}
      >
        <CircleAlert />
        <AlertDescription className="text-[13px] leading-5">
          <strong className="block font-semibold">
            {owner
              ? `${request.requestedBy.fullName} đề nghị xuất bản khóa học`
              : 'Đang chờ duyệt xuất bản'}
          </strong>
          Gửi lúc {updatedLabel(request.requestedAt)}.{' '}
          {owner
            ? 'Xem nội dung rồi bấm Duyệt và xuất bản hoặc Từ chối ở tab Thông tin hoặc Nội dung.'
            : 'Nội dung và thông tin khóa tạm khóa đến khi được duyệt; rút yêu cầu ở tab Thông tin hoặc Nội dung để sửa tiếp.'}
          {request.note ? <span className="mt-1 block italic">“{request.note}”</span> : null}
        </AlertDescription>
      </Alert>
    )
  }
  if (request?.status === 'REJECTED') {
    return (
      <Alert
        role="note"
        variant="warning"
        className="mb-5"
        dismissKey={`publish-request:${request.id}:${request.status}`}
      >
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
