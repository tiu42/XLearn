import { useState, type ReactNode } from 'react'
import { Link } from '@tanstack/react-router'
import {
  Archive,
  ArchiveRestore,
  Ellipsis,
  Lock,
  Play,
  RotateCcw,
  Send,
  Trash2,
} from 'lucide-react'

import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogBody,
  DialogClose,
  DialogContent,
  DialogFooter,
} from '@/components/ui/dialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'

import { useExamAction, type AuthoringExam, type ExamAction } from './api'
import { examError } from './errors'
import { issueText } from './format'

type Text = { title: string; description: string; confirm: string; busy: string; done: string }

function textOf(action: ExamAction, exam: AuthoringExam): Text {
  switch (action) {
    case 'publish':
      return {
        title: 'Xuất bản kỳ thi?',
        description: `${exam.candidateCount} thí sinh sẽ thấy kỳ thi ngay. ${
          exam.openAt
            ? 'Thí sinh vào làm được trong khoảng thời gian đã đặt.'
            : 'Kỳ thi chưa có giờ mở: thí sinh chỉ vào làm được sau khi bạn mở.'
        }`,
        confirm: 'Xuất bản',
        busy: 'Đang xuất bản…',
        done: 'Đã xuất bản kỳ thi.',
      }
    case 'open':
      return {
        title: exam.state === 'ENDED' ? 'Mở lại kỳ thi?' : 'Mở kỳ thi ngay?',
        description:
          exam.state === 'ENDED'
            ? 'Thí sinh còn lượt sẽ vào làm được ngay, cho đến khi bạn đóng kỳ thi. Các bài đã nộp giữ nguyên.'
            : 'Giờ mở đổi thành bây giờ và thí sinh vào làm được ngay.',
        confirm: exam.state === 'ENDED' ? 'Mở lại' : 'Mở ngay',
        busy: 'Đang mở…',
        done: 'Đã mở kỳ thi.',
      }
    case 'close':
      return {
        title: 'Đóng kỳ thi ngay?',
        description:
          'Giờ đóng đổi thành bây giờ. Bài đang làm dở được nộp ngay với những câu đã lưu, và không ai bắt đầu lượt mới được nữa.',
        confirm: 'Đóng ngay',
        busy: 'Đang đóng…',
        done: 'Đã đóng kỳ thi.',
      }
    case 'archive':
      return {
        title: 'Lưu trữ kỳ thi?',
        description:
          'Kỳ thi ẩn khỏi danh sách của thí sinh chưa làm. Người đã làm vẫn xem được kết quả của mình.',
        confirm: 'Lưu trữ',
        busy: 'Đang lưu trữ…',
        done: 'Đã lưu trữ kỳ thi.',
      }
    case 'unarchive':
      return {
        title: 'Khôi phục kỳ thi?',
        description: 'Kỳ thi trở lại với thời gian và thí sinh như trước khi lưu trữ.',
        confirm: 'Khôi phục',
        busy: 'Đang khôi phục…',
        done: 'Đã khôi phục kỳ thi.',
      }
    case 'publishResults':
      return {
        title: 'Công bố điểm?',
        description: `Thí sinh thấy điểm của mình ngay, và điểm của các lượt nộp sau cũng hiện khi chấm xong.${
          exam.issuesCertificate ? ' Người đạt được cấp chứng chỉ.' : ''
        }${exam.isFinalExam ? ' Khóa học của người đạt được xét hoàn thành.' : ''} Không thu hồi được sau khi công bố.`,
        confirm: 'Công bố điểm',
        busy: 'Đang công bố…',
        done: 'Đã công bố điểm.',
      }
    case 'delete':
      return {
        title: 'Xóa kỳ thi?',
        description: 'Bản nháp, đề thi và danh sách thí sinh sẽ bị xóa hẳn, không khôi phục được.',
        confirm: 'Xóa kỳ thi',
        busy: 'Đang xóa…',
        done: '',
      }
  }
}

const ITEM = 'gap-2.5 px-2.5 py-2'

/** Everything done to the exam as a whole, under "⋯" beside its title. */
export function ExamMenu({
  exam,
  hasUnsavedChanges,
  onDone,
  onDeleted,
}: {
  exam: AuthoringExam
  /** On this page: publishing would leave them out, and the page starts again after an action. */
  hasUnsavedChanges: boolean
  onDone: (notice: string) => void
  onDeleted: () => void
}) {
  const [action, setAction] = useState<ExamAction | null>(null)
  const [showingIssues, setShowingIssues] = useState(false)
  const { state } = exam

  /** Waits until what is typed on the page is saved. */
  const item = (icon: ReactNode, label: string, onSelect: () => void) => (
    <DropdownMenuItem className={ITEM} disabled={hasUnsavedChanges} onSelect={onSelect}>
      {icon}
      {hasUnsavedChanges ? `${label} (lưu thay đổi trước)` : label}
    </DropdownMenuItem>
  )

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            type="button"
            variant="ghost"
            size="icon-lg"
            aria-label={`Thao tác với kỳ thi ${exam.title}`}
          >
            <Ellipsis className="size-5" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-72">
          {state === 'DRAFT'
            ? item(<Send />, 'Xuất bản', () =>
                exam.issues.length ? setShowingIssues(true) : setAction('publish'),
              )
            : null}
          {state === 'UPCOMING' ? item(<Play />, 'Mở ngay', () => setAction('open')) : null}
          {state === 'ENDED' ? item(<RotateCcw />, 'Mở lại', () => setAction('open')) : null}
          {state === 'ONGOING' ? item(<Lock />, 'Đóng ngay', () => setAction('close')) : null}
          {state === 'DRAFT' ? (
            <DropdownMenuItem
              variant="destructive"
              className={ITEM}
              disabled={!exam.canDelete}
              onSelect={() => setAction('delete')}
            >
              <Trash2 />
              {exam.canDelete ? 'Xóa' : 'Xóa (khóa học đang dùng)'}
            </DropdownMenuItem>
          ) : null}
          {state === 'ARCHIVED' ? (
            <DropdownMenuItem className={ITEM} onSelect={() => setAction('unarchive')}>
              <ArchiveRestore />
              Khôi phục
            </DropdownMenuItem>
          ) : null}
          {state === 'UPCOMING' || state === 'ENDED' ? (
            <DropdownMenuItem
              className={ITEM}
              disabled={exam.isFinalExam || hasUnsavedChanges}
              onSelect={() => setAction('archive')}
            >
              <Archive />
              {exam.isFinalExam ? 'Lưu trữ (đang là kỳ thi cuối khóa)' : 'Lưu trữ'}
            </DropdownMenuItem>
          ) : null}
        </DropdownMenuContent>
      </DropdownMenu>
      {showingIssues ? <IssuesDialog exam={exam} onClose={() => setShowingIssues(false)} /> : null}
      <ActionDialog
        exam={exam}
        action={action}
        onClose={() => setAction(null)}
        onDone={onDone}
        onDeleted={onDeleted}
      />
    </>
  )
}

/** Beside the tabs, once there are attempts whose scores are not published. */
export function PublishResultsButton({
  exam,
  hasUnsavedChanges,
  onDone,
}: {
  exam: AuthoringExam
  hasUnsavedChanges: boolean
  onDone: (notice: string) => void
}) {
  const [asking, setAsking] = useState(false)
  const hasScores = exam.state !== 'DRAFT' && exam.state !== 'ARCHIVED' && exam.attemptCount > 0
  if (!hasScores || exam.resultsPublishedAt) return null
  return (
    <>
      <Button
        type="button"
        size="m"
        disabled={hasUnsavedChanges || exam.pendingGradingCount > 0}
        title={
          hasUnsavedChanges
            ? 'Lưu thay đổi trước'
            : exam.pendingGradingCount > 0
              ? `Còn ${exam.pendingGradingCount} bài chờ chấm`
              : undefined
        }
        onClick={() => setAsking(true)}
      >
        Công bố điểm
      </Button>
      <ActionDialog
        exam={exam}
        action={asking ? 'publishResults' : null}
        onClose={() => setAsking(false)}
        onDone={onDone}
      />
    </>
  )
}

/** Asks before `action` is done. */
function ActionDialog({
  exam,
  action,
  onClose,
  onDone,
  onDeleted,
}: {
  exam: AuthoringExam
  action: ExamAction | null
  onClose: () => void
  onDone: (notice: string) => void
  onDeleted?: () => void
}) {
  const mutation = useExamAction(exam.id)
  const text = action ? textOf(action, exam) : null

  function close() {
    mutation.reset()
    onClose()
  }

  async function confirm() {
    if (!action || !text) return
    try {
      const next = await mutation.mutateAsync(action)
      onClose()
      if (next) onDone(text.done)
      else onDeleted?.()
    } catch {
      // Shown in the dialog.
    }
  }

  return (
    <AlertDialog
      open={text !== null}
      onOpenChange={(open) => !open && !mutation.isPending && close()}
    >
      {text ? (
        <AlertDialogContent>
          <AlertDialogTitle>{text.title}</AlertDialogTitle>
          <AlertDialogDescription>
            <span className="mb-1 block font-semibold break-words text-foreground">
              {exam.title}
            </span>
            {text.description}
          </AlertDialogDescription>
          {mutation.isError ? (
            <p role="alert" className="text-[13px] leading-5 text-primary-700">
              {examError(mutation.error)}
            </p>
          ) : null}
          <AlertDialogFooter>
            <AlertDialogCancel asChild>
              <Button
                variant="outline"
                size="m"
                className="border-input bg-surface"
                disabled={mutation.isPending}
              >
                Hủy
              </Button>
            </AlertDialogCancel>
            <Button size="m" disabled={mutation.isPending} onClick={() => void confirm()}>
              {mutation.isPending ? text.busy : text.confirm}
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      ) : null}
    </AlertDialog>
  )
}

const TAB_LINK = {
  settings: '/teach/exams/$examId',
  questions: '/teach/exams/$examId/questions',
  candidates: '/teach/exams/$examId/candidates',
} as const

/** UC-20 5a: what is missing, with the page to put it right on. */
function IssuesDialog({ exam, onClose }: { exam: AuthoringExam; onClose: () => void }) {
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent title="Chưa thể xuất bản" className="w-[600px]">
        <DialogBody>
          <p className="text-[13px] leading-5 text-muted-foreground">
            Sửa các lỗi dưới đây rồi xuất bản lại.
          </p>
          <ul className="flex flex-col gap-3">
            {exam.issues.map((issue) => {
              const { text, tab } = issueText(issue, exam)
              return (
                <li
                  key={`${issue.code}-${issue.field}`}
                  className="flex items-center gap-4 rounded-xl bg-warning-subtle px-4 py-3"
                >
                  <span aria-hidden className="font-semibold text-destructive">
                    !
                  </span>
                  <p className="min-w-0 flex-1 text-sm leading-[21px] font-semibold break-words">
                    {text}
                  </p>
                  <Button
                    asChild
                    variant="outline"
                    size="s"
                    className="shrink-0 border-input bg-surface"
                  >
                    <Link to={TAB_LINK[tab]} params={{ examId: exam.id }} onClick={onClose}>
                      Mở trang
                    </Link>
                  </Button>
                </li>
              )
            })}
          </ul>
        </DialogBody>
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="outline" size="m" className="border-input bg-surface">
              Đóng
            </Button>
          </DialogClose>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
