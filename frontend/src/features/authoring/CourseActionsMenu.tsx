import { useRef, useState } from 'react'
import { Archive, ArchiveRestore, Copy, Ellipsis, Eye, Trash2 } from 'lucide-react'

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
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { errorMessage } from '@/lib/problem'

import { useCourseAction, type CourseAction, type CourseStatus, type LoadedCourse } from './api'
import { SavedCoursePreview } from './CoursePreview'
import { DuplicateDialog, type DuplicableCourse } from './DuplicateDialog'

const TEXT: Record<
  CourseAction,
  { title: string; description: string; confirm: string; busy: string }
> = {
  archive: {
    title: 'Lưu trữ khóa học?',
    description:
      'Khóa sẽ ẩn khỏi danh mục và người học không mở được bài nữa. Lịch sử học và chứng chỉ được giữ nguyên. Bạn có thể khôi phục bất cứ lúc nào.',
    confirm: 'Lưu trữ',
    busy: 'Đang lưu trữ…',
  },
  unarchive: {
    title: 'Khôi phục khóa học?',
    description:
      'Khóa trở lại trạng thái Đã xuất bản: người đang học mở lại được bài, và khóa hiện trong danh mục nếu đang cho tự đăng ký.',
    confirm: 'Khôi phục',
    busy: 'Đang khôi phục…',
  },
  delete: {
    title: 'Xóa khóa học?',
    description: 'Khóa sẽ biến mất khỏi danh sách và không khôi phục được từ giao diện.',
    confirm: 'Xóa khóa học',
    busy: 'Đang xóa…',
  },
}

const ITEM = 'gap-2.5 px-2.5 py-2'

/**
 * "⋯": preview and duplicate, then archive, restore or delete, each asked about first (UC-15).
 * Duplicating is for a training manager, the rest for the course's owner (22/12/2026).
 */
export function CourseActionsMenu({
  course,
  canDelete,
  owner,
  canDuplicate,
  withPreview = false,
  hasUnsavedChanges,
  onDone,
  className,
}: {
  /** `editable` false: the course is only seen, not taught (a training manager's "Tất cả"). */
  course: DuplicableCourse & { status: CourseStatus; editable?: boolean }
  canDelete: boolean
  owner: boolean
  canDuplicate: boolean
  /** The edit page has its own button, for what is in the form. */
  withPreview?: boolean
  hasUnsavedChanges?: boolean
  /** With the course as it is now, or null once deleted. */
  onDone?: (result: LoadedCourse | null) => void
  className?: string
}) {
  const mutation = useCourseAction(course.id)
  const [open, setOpen] = useState(false)
  // Kept while the dialog closes, so that its text does not jump.
  const [action, setAction] = useState<CourseAction>('archive')
  const text = TEXT[action]
  const trigger = useRef<HTMLButtonElement>(null)
  const [previewing, setPreviewing] = useState(false)
  const [duplicating, setDuplicating] = useState(false)
  /** A new form each time it opens. */
  const [copies, setCopies] = useState(0)

  if (!withPreview && !owner && !canDuplicate) return null

  function ask(next: CourseAction) {
    mutation.reset()
    setAction(next)
    setOpen(true)
  }

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            ref={trigger}
            variant="ghost"
            size="icon-lg"
            aria-label={`Thao tác với khóa ${course.title}`}
            className={className}
          >
            <Ellipsis className="size-5" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-60">
          {withPreview ? (
            <DropdownMenuItem className={ITEM} onSelect={() => setPreviewing(true)}>
              <Eye />
              Xem trước
            </DropdownMenuItem>
          ) : null}
          {canDuplicate ? (
            <DropdownMenuItem
              className={ITEM}
              onSelect={() => {
                setCopies(copies + 1)
                setDuplicating(true)
              }}
            >
              <Copy />
              Nhân bản
            </DropdownMenuItem>
          ) : null}
          {owner && course.status === 'PUBLISHED' ? (
            <DropdownMenuItem className={ITEM} onSelect={() => ask('archive')}>
              <Archive />
              Lưu trữ
            </DropdownMenuItem>
          ) : null}
          {owner && course.status === 'ARCHIVED' ? (
            <DropdownMenuItem className={ITEM} onSelect={() => ask('unarchive')}>
              <ArchiveRestore />
              Khôi phục
            </DropdownMenuItem>
          ) : null}
          {owner ? (
            <DropdownMenuItem
              variant="destructive"
              className={ITEM}
              disabled={!canDelete}
              onSelect={() => ask('delete')}
            >
              <Trash2 />
              {canDelete ? 'Xóa' : 'Xóa (đã có người học hoặc kỳ thi)'}
            </DropdownMenuItem>
          ) : null}
        </DropdownMenuContent>
      </DropdownMenu>

      {previewing ? (
        <SavedCoursePreview
          course={course}
          editable={course.editable}
          onBack={() => {
            setPreviewing(false)
            setTimeout(() => trigger.current?.focus({ preventScroll: true }))
          }}
        />
      ) : null}
      <DuplicateDialog
        key={copies}
        course={course}
        hasUnsavedChanges={hasUnsavedChanges}
        open={duplicating}
        onOpenChange={setDuplicating}
      />
      <AlertDialog open={open} onOpenChange={(next) => !mutation.isPending && setOpen(next)}>
        <AlertDialogContent>
          <AlertDialogTitle>{text.title}</AlertDialogTitle>
          <AlertDialogDescription>
            <span className="mb-1 block font-semibold break-words text-foreground">
              {course.title}
            </span>
            {text.description}
          </AlertDialogDescription>
          {mutation.isError ? (
            <p role="alert" className="text-[13px] leading-5 text-primary-700">
              {errorMessage(mutation.error)}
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
            <Button
              size="m"
              disabled={mutation.isPending}
              onClick={() =>
                mutation.mutate(action, {
                  onSuccess: (result) => {
                    setOpen(false)
                    onDone?.(result)
                  },
                })
              }
            >
              {mutation.isPending ? text.busy : text.confirm}
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  )
}
