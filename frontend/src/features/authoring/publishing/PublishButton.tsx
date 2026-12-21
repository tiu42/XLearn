import { useState } from 'react'
import { Link } from '@tanstack/react-router'
import { CircleCheck } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Dialog, DialogBody, DialogClose, DialogContent, DialogFooter } from '@/components/ui/dialog'
import { ApiError } from '@/lib/problem'

import type { AuthoringCourse } from '../api'
import {
  usePublishCheck,
  usePublishCourse,
  type PublishCheck,
  type PublishIssue,
} from './api'
import { issueTarget, issueText } from './issues'

/** Checks first, then says what is wrong or asks to go on (UC-15 6, 6a, 6b). */
export function PublishButton({
  course,
  hasUnsavedChanges,
  onPublished,
  onError,
}: {
  course: AuthoringCourse
  /** On this page: they would be left out. */
  hasUnsavedChanges: boolean
  onPublished: () => void
  onError: (error: Error) => void
}) {
  const [found, setFound] = useState<PublishCheck | null>(null)
  const check = usePublishCheck(course.id)
  const publish = usePublishCourse(course.id)
  if (course.status === 'ARCHIVED') return null

  const again = course.status === 'PUBLISHED'
  const upToDate = again && !course.hasUnpublishedChanges
  const label = again ? 'Xuất bản lại' : 'Xuất bản'

  async function look() {
    try {
      setFound(await check.mutateAsync())
    } catch (error) {
      onError(error as Error)
    }
  }

  async function confirm() {
    try {
      await publish.mutateAsync()
      setFound(null)
      onPublished()
    } catch (error) {
      setFound(null)
      // Something has changed since it was checked: show what.
      if (error instanceof ApiError && error.code === 'PUBLISH_CHECK_FAILED') await look()
      else onError(error as Error)
    }
  }

  return (
    <>
      <Button
        size="m"
        disabled={hasUnsavedChanges || upToDate || check.isPending || publish.isPending}
        title={
          hasUnsavedChanges
            ? 'Lưu thay đổi trước khi xuất bản'
            : upToDate
              ? 'Người học đang thấy bản mới nhất'
              : undefined
        }
        onClick={() => void look()}
      >
        {check.isPending ? 'Đang kiểm tra…' : label}
      </Button>
      {found ? (
        <Dialog open onOpenChange={(open) => !open && !publish.isPending && setFound(null)}>
          {found.canPublish ? (
            <DialogContent title={`${label} khóa học?`}>
              <DialogBody>
                <p className="text-sm leading-[21px] text-muted-foreground">
                  {again
                    ? 'Mọi thay đổi trong bản nháp sẽ đến người học ngay. Tiến độ và các bài đã hoàn thành được giữ nguyên; bài video hoặc slide vừa thay tệp sẽ học lại từ đầu với người chưa học xong.'
                    : 'Người học sẽ thấy khóa học và vào học được ngay theo thiết lập ghi danh của khóa.'}
                </p>
                {found.skipped.length ? (
                  <>
                    <p className="text-sm leading-[21px]">
                      Các bài tùy chọn sau chưa xong nên chưa được đưa đến người học lần này:
                    </p>
                    <IssueList issues={found.skipped} courseId={course.id} />
                  </>
                ) : null}
              </DialogBody>
              <DialogFooter>
                <DialogClose asChild>
                  <Button
                    variant="outline"
                    size="m"
                    className="border-input bg-surface"
                    disabled={publish.isPending}
                  >
                    Hủy
                  </Button>
                </DialogClose>
                <Button size="m" disabled={publish.isPending} onClick={() => void confirm()}>
                  {publish.isPending ? 'Đang xuất bản…' : label}
                </Button>
              </DialogFooter>
            </DialogContent>
          ) : (
            <DialogContent title="Chưa thể xuất bản" className="w-[600px]">
              <DialogBody>
                <p className="text-[13px] leading-5 text-muted-foreground">
                  Sửa các lỗi dưới đây rồi xuất bản lại. Bài tùy chọn chưa xong không chặn xuất bản.
                </p>
                <IssueList issues={found.issues} courseId={course.id} />
                <Passed issues={found.issues} />
              </DialogBody>
              <DialogFooter>
                <DialogClose asChild>
                  <Button variant="outline" size="m" className="border-input bg-surface">
                    Đóng
                  </Button>
                </DialogClose>
              </DialogFooter>
            </DialogContent>
          )}
        </Dialog>
      ) : null}
    </>
  )
}

function IssueList({ issues, courseId }: { issues: PublishIssue[]; courseId: string }) {
  return (
    <ul className="flex flex-col gap-3">
      {issues.map((issue, i) => {
        const { title, hint } = issueText(issue)
        return (
          <li
            key={i} // the list never changes while it is shown
            className="flex items-center gap-4 rounded-xl bg-warning-subtle px-4 py-3"
          >
            <span aria-hidden className="font-semibold text-destructive">
              !
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-sm leading-[21px] font-semibold break-words">
                {issue.lessonTitle ? `${issue.lessonTitle} · ${title}` : title}
              </p>
              <p className="text-[13px] leading-5 break-words text-muted-foreground">{hint}</p>
            </div>
            <IssueLink issue={issue} courseId={courseId} />
          </li>
        )
      })}
    </ul>
  )
}

function IssueLink({ issue, courseId }: { issue: PublishIssue; courseId: string }) {
  const target = issueTarget(issue)
  if (target === 'none') return null
  return (
    <Button asChild variant="outline" size="m" className="shrink-0 border-input bg-surface">
      {target === 'bank' ? (
        <Link to="/teach/courses/$courseId/questions" params={{ courseId }}>
          Mở ngân hàng
        </Link>
      ) : target === 'info' ? (
        <Link to="/teach/courses/$courseId/edit" params={{ courseId }}>
          Mở thông tin
        </Link>
      ) : (
        <Link to="/teach/lessons/$lessonId/edit" params={{ lessonId: issue.lessonId ?? '' }}>
          {issue.lessonType === 'QUIZ' ? 'Mở quiz' : 'Mở bài'}
        </Link>
      )}
    </Button>
  )
}

/** What the course as a whole already has right. */
function Passed({ issues }: { issues: PublishIssue[] }) {
  const failed = new Set(issues.map((issue) => issue.code))
  const passed = [
    failed.has('FINAL_EXAM_MISSING') ? null : 'Đã đặt điều kiện hoàn thành',
    failed.has('NO_REQUIRED_LESSON') ? null : 'Có ít nhất 1 bài bắt buộc',
  ].filter((line) => line !== null)
  if (!passed.length) return null
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-[13px] leading-5 text-success">
      {passed.map((line) => (
        <li key={line} className="flex items-center gap-1.5">
          <CircleCheck aria-hidden className="size-4" />
          {line}
        </li>
      ))}
    </ul>
  )
}
