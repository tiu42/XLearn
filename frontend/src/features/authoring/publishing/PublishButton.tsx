import { useState } from 'react'
import { Link } from '@tanstack/react-router'
import { CircleCheck } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Dialog, DialogBody, DialogClose, DialogContent, DialogFooter } from '@/components/ui/dialog'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { ApiError } from '@/lib/problem'
import { cn } from '@/lib/utils'

import type { AuthoringCourse } from '../api'
import {
  useApproveRequest,
  usePublishCheck,
  usePublishCourse,
  useRejectRequest,
  useRequestPublishing,
  useWithdrawRequest,
  type PublishCheck,
  type PublishIssue,
} from './api'
import { changeText, type PublishChange } from './changes'
import { issueTarget, issueText } from './issues'

type Mode = 'publish' | 'request' | 'approve'

const LABELS: Record<Mode, { button: string; again?: string; busy: string; done: string }> = {
  publish: {
    button: 'Xuất bản',
    again: 'Xuất bản lại',
    busy: 'Đang xuất bản…',
    done: 'Đã xuất bản khóa học.',
  },
  request: {
    button: 'Gửi duyệt',
    busy: 'Đang gửi…',
    done: 'Đã gửi yêu cầu xuất bản. Nội dung khóa tạm khóa đến khi được duyệt hoặc bạn rút yêu cầu.',
  },
  approve: {
    button: 'Duyệt và xuất bản',
    busy: 'Đang xuất bản…',
    done: 'Đã duyệt và xuất bản khóa học.',
  },
}

/**
 * Publishing by role (22/12/2026): the owner publishes, or approves or rejects what an instructor
 * asked for; an invited instructor asks the owner, or withdraws the request to go on editing.
 * On both tabs that make drafts, Thông tin (inside its form) and Nội dung.
 */
export function PublishButton({
  course,
  hasUnsavedChanges,
  onDone,
  onError,
}: {
  course: AuthoringCourse
  /** On this page: they would be left out. */
  hasUnsavedChanges: boolean
  onDone: (message: string) => void
  onError: (error: Error) => void
}) {
  if (course.status === 'ARCHIVED') return null
  const pending = course.publishRequest?.status === 'PENDING' ? course.publishRequest : null
  const props = { course, hasUnsavedChanges, onDone, onError }
  if (course.myRole === 'OWNER') {
    return pending ? (
      <>
        <RejectButton {...props} requestId={pending.id} />
        <CheckedButton {...props} mode="approve" requestId={pending.id} />
      </>
    ) : (
      <CheckedButton {...props} mode="publish" />
    )
  }
  return pending ? (
    <WithdrawButton {...props} requestId={pending.id} />
  ) : (
    <CheckedButton {...props} mode="request" />
  )
}

type Props = {
  course: AuthoringCourse
  hasUnsavedChanges: boolean
  onDone: (message: string) => void
  onError: (error: Error) => void
}

/** Checks first, then says what is wrong or asks to go on (UC-15 6, 6a, 6b). */
function CheckedButton({
  course,
  hasUnsavedChanges,
  onDone,
  onError,
  mode,
  requestId = '',
}: Props & { mode: Mode; requestId?: string }) {
  const [found, setFound] = useState<PublishCheck | null>(null)
  const [note, setNote] = useState('')
  const check = usePublishCheck(course.id)
  const publish = usePublishCourse(course.id)
  const ask = useRequestPublishing(course.id)
  const approve = useApproveRequest(course.id, requestId)
  const sending = publish.isPending || ask.isPending || approve.isPending

  const again = course.status === 'PUBLISHED'
  const upToDate = again && !course.hasUnpublishedChanges && mode !== 'approve'
  const text = LABELS[mode]
  const label = again && text.again ? text.again : text.button

  async function look() {
    try {
      setNote('')
      setFound(await check.mutateAsync())
    } catch (error) {
      onError(error as Error)
    }
  }

  async function confirm() {
    try {
      const message = note.trim() || null
      if (mode === 'publish') await publish.mutateAsync()
      else if (mode === 'request') await ask.mutateAsync(message)
      else await approve.mutateAsync(message)
      setFound(null)
      onDone(text.done)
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
        type="button"
        size="m"
        disabled={hasUnsavedChanges || upToDate || check.isPending || sending}
        title={
          hasUnsavedChanges
            ? mode === 'request'
              ? 'Lưu thay đổi trước khi gửi duyệt'
              : 'Lưu thay đổi trước khi xuất bản'
            : upToDate
              ? 'Người học đang thấy bản mới nhất'
              : undefined
        }
        onClick={() => void look()}
      >
        {check.isPending ? 'Đang kiểm tra…' : label}
      </Button>
      {found ? (
        <Dialog open onOpenChange={(open) => !open && !sending && setFound(null)}>
          {found.canPublish ? (
            <DialogContent
              title={
                mode === 'request'
                  ? 'Gửi yêu cầu xuất bản?'
                  : mode === 'approve'
                    ? 'Duyệt và xuất bản khóa học?'
                    : `${label} khóa học?`
              }
            >
              <DialogBody>
                <p className="text-sm leading-[21px] text-muted-foreground">
                  {mode === 'request'
                    ? 'Quản lý đào tạo phụ trách khóa sẽ xem và xuất bản. Trong lúc chờ, nội dung và thông tin khóa không sửa được; bạn có thể rút yêu cầu để sửa tiếp.'
                    : again
                      ? 'Các thay đổi dưới đây sẽ đến người học ngay. Tiến độ và các bài đã hoàn thành được giữ nguyên; bài video hoặc slide vừa thay tệp sẽ học lại từ đầu với người chưa học xong.'
                      : 'Người học sẽ thấy khóa học và vào học được ngay theo thiết lập ghi danh của khóa.'}
                </p>
                <ChangeList changes={found.changes} />
                {found.skipped.length ? (
                  <>
                    <p className="text-sm leading-[21px]">
                      Các bài tùy chọn sau chưa xong nên chưa được đưa đến người học lần này:
                    </p>
                    <IssueList
                      issues={found.skipped}
                      courseId={course.id}
                      onFollow={() => setFound(null)}
                    />
                  </>
                ) : null}
                {mode === 'publish' ? null : (
                  <div className="flex flex-col gap-2">
                    <Label htmlFor="publish-note">
                      {mode === 'request' ? 'Lời nhắn cho người duyệt' : 'Ghi chú cho người gửi'}{' '}
                      <span className="font-normal text-muted-foreground">(không bắt buộc)</span>
                    </Label>
                    <Textarea
                      id="publish-note"
                      className="min-h-20"
                      maxLength={1000}
                      value={note}
                      onChange={(event) => setNote(event.target.value)}
                    />
                  </div>
                )}
              </DialogBody>
              <DialogFooter>
                <DialogClose asChild>
                  <Button
                    variant="outline"
                    size="m"
                    className="border-input bg-surface"
                    disabled={sending}
                  >
                    Hủy
                  </Button>
                </DialogClose>
                <Button size="m" disabled={sending} onClick={() => void confirm()}>
                  {sending ? text.busy : label}
                </Button>
              </DialogFooter>
            </DialogContent>
          ) : (
            <DialogContent
              title={mode === 'request' ? 'Chưa thể gửi duyệt' : 'Chưa thể xuất bản'}
              className="w-[600px]"
            >
              <DialogBody>
                <p className="text-[13px] leading-5 text-muted-foreground">
                  Sửa các lỗi dưới đây rồi thử lại. Bài tùy chọn chưa xong không chặn xuất bản.
                </p>
                <IssueList
                  issues={found.issues}
                  courseId={course.id}
                  onFollow={() => setFound(null)}
                />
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

/** What learners will see differently; nothing for a first publishing (24/12/2026). */
function ChangeList({ changes }: { changes: PublishChange[] }) {
  if (!changes.length) return null
  return (
    <section aria-label="Những gì sẽ thay đổi" className="rounded-xl border px-4 py-3">
      <h3 className="text-sm leading-[21px] font-semibold">
        Những gì sẽ thay đổi ({changes.length})
      </h3>
      <ul className="mt-1.5 flex list-disc flex-col gap-1 pl-5 text-sm leading-[21px]">
        {changes.map((change, i) => (
          <li
            key={i} // the list never changes while it is shown
            className={cn(
              'break-words',
              change.kind === 'LESSON_REMOVED' && 'font-semibold text-destructive',
            )}
          >
            {changeText(change)}
          </li>
        ))}
      </ul>
    </section>
  )
}

function WithdrawButton({ course, onDone, onError, requestId }: Props & { requestId: string }) {
  const withdraw = useWithdrawRequest(course.id, requestId)
  return (
    <Button
      type="button"
      size="m"
      variant="outline"
      className="border-input bg-surface"
      disabled={withdraw.isPending}
      onClick={() => {
        withdraw.mutate(null, {
          onSuccess: () => onDone('Đã rút yêu cầu xuất bản. Bạn có thể sửa nội dung tiếp.'),
          onError: (error) => onError(error),
        })
      }}
    >
      {withdraw.isPending ? 'Đang rút…' : 'Rút yêu cầu'}
    </Button>
  )
}

/** A reason is needed: the instructor reads it to know what to change. */
function RejectButton({ course, onDone, onError, requestId }: Props & { requestId: string }) {
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState('')
  const reject = useRejectRequest(course.id, requestId)
  return (
    <>
      <Button
        type="button"
        size="m"
        variant="outline"
        className="border-input bg-surface"
        onClick={() => {
          setReason('')
          setOpen(true)
        }}
      >
        Từ chối
      </Button>
      <Dialog open={open} onOpenChange={(next) => !reject.isPending && setOpen(next)}>
        <DialogContent title="Từ chối yêu cầu xuất bản?">
          <DialogBody>
            <p className="text-sm leading-[21px] text-muted-foreground">
              Khóa học không được xuất bản. Người gửi thấy lý do và sửa tiếp được nội dung.
            </p>
            <div className="flex flex-col gap-2">
              <Label htmlFor="reject-reason">Lý do</Label>
              <Textarea
                id="reject-reason"
                className="min-h-24"
                maxLength={1000}
                value={reason}
                onChange={(event) => setReason(event.target.value)}
              />
            </div>
          </DialogBody>
          <DialogFooter>
            <DialogClose asChild>
              <Button
                variant="outline"
                size="m"
                className="border-input bg-surface"
                disabled={reject.isPending}
              >
                Hủy
              </Button>
            </DialogClose>
            <Button
              size="m"
              variant="destructive"
              disabled={!reason.trim() || reject.isPending}
              onClick={() => {
                reject.mutate(reason.trim(), {
                  onSuccess: () => {
                    setOpen(false)
                    onDone('Đã từ chối yêu cầu xuất bản.')
                  },
                  onError: (error) => {
                    setOpen(false)
                    onError(error)
                  },
                })
              }}
            >
              {reject.isPending ? 'Đang gửi…' : 'Từ chối'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}

function IssueList({
  issues,
  courseId,
  onFollow,
}: {
  issues: PublishIssue[]
  courseId: string
  /** The link may lead to the page already open. */
  onFollow: () => void
}) {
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
            <IssueLink issue={issue} courseId={courseId} onFollow={onFollow} />
          </li>
        )
      })}
    </ul>
  )
}

function IssueLink({
  issue,
  courseId,
  onFollow,
}: {
  issue: PublishIssue
  courseId: string
  onFollow: () => void
}) {
  const target = issueTarget(issue)
  if (target === 'none') return null
  return (
    <Button asChild variant="outline" size="m" className="shrink-0 border-input bg-surface">
      {target === 'bank' ? (
        <Link to="/teach/courses/$courseId/questions" params={{ courseId }} onClick={onFollow}>
          Mở ngân hàng
        </Link>
      ) : target === 'info' ? (
        <Link to="/teach/courses/$courseId/edit" params={{ courseId }} onClick={onFollow}>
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
