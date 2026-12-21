import { useId, useState } from 'react'
import { useNavigate } from '@tanstack/react-router'

import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Dialog,
  DialogBody,
  DialogClose,
  DialogContent,
  DialogFooter,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { FormField } from '@/features/auth/FormField'
import { errorMessage } from '@/lib/problem'

import { useDuplicateCourse } from './api'

export type DuplicableCourse = { id: string; title: string; approvedQuestionCount: number }

const MAX_TITLE = 250

/** UC-15 1b, Figma 347:18211. The source is the course whose menu was opened. */
export function DuplicateDialog({
  course,
  hasUnsavedChanges = false,
  open,
  onOpenChange,
}: {
  course: DuplicableCourse
  /** In the form under it: only what is saved gets copied. */
  hasUnsavedChanges?: boolean
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const uid = useId()
  const navigate = useNavigate()
  const duplicate = useDuplicateCourse(course.id)
  const [title, setTitle] = useState(() => `${course.title.slice(0, MAX_TITLE - 10)} (bản sao)`)
  const [withQuestions, setWithQuestions] = useState(true)
  const [tooShort, setTooShort] = useState(false)
  const hasQuestions = course.approvedQuestionCount > 0

  function submit() {
    if (title.trim().length < 3) return setTooShort(true)
    duplicate.mutate(
      { title: title.trim(), includeQuestionBank: hasQuestions && withQuestions },
      {
        onSuccess: (copy) => {
          onOpenChange(false)
          void navigate({
            to: '/teach/courses/$courseId/edit',
            params: { courseId: copy.id },
            state: { courseCreated: 'duplicated' },
          })
        },
      },
    )
  }

  return (
    <Dialog open={open} onOpenChange={(next) => !duplicate.isPending && onOpenChange(next)}>
      <DialogContent title="Nhân bản khóa học">
        <form
          noValidate
          className="flex min-h-0 flex-col"
          onSubmit={(e) => {
            e.preventDefault()
            e.stopPropagation() // React would also send the form of the page under it
            submit()
          }}
        >
          <DialogBody>
            <div className="text-sm leading-[21px]">
              <p className="font-semibold">Khóa nguồn</p>
              <p className="mt-1 wrap-anywhere text-text-secondary">{course.title}</p>
              {hasUnsavedChanges ? (
                <p className="mt-1 text-[13px] leading-5 text-warning">
                  Khóa này có thay đổi chưa lưu. Bản sao chỉ gồm những gì đã lưu.
                </p>
              ) : null}
            </div>
            <FormField
              id={`${uid}-title`}
              label="Tên khóa mới"
              error={tooShort ? 'Tên khóa học cần ít nhất 3 ký tự.' : undefined}
            >
              <Input
                id={`${uid}-title`}
                value={title}
                maxLength={MAX_TITLE}
                aria-invalid={tooShort}
                aria-describedby={tooShort ? `${uid}-title-error` : undefined}
                onFocus={(e) => e.target.select()}
                onChange={(e) => {
                  setTitle(e.target.value)
                  setTooShort(false)
                }}
              />
            </FormField>
            {hasQuestions ? (
              <div className="flex items-start gap-2.5">
                <Checkbox
                  id={`${uid}-questions`}
                  className="mt-0.5"
                  checked={withQuestions}
                  onCheckedChange={(checked) => setWithQuestions(checked === true)}
                />
                <label htmlFor={`${uid}-questions`} className="text-sm leading-[21px]">
                  Sao chép kèm câu hỏi Đã duyệt trong ngân hàng của khóa (
                  {course.approvedQuestionCount} câu)
                  {withQuestions ? null : (
                    <span className="mt-0.5 block text-[13px] leading-5 text-warning">
                      Các câu hỏi cố định trong quiz và mốc câu hỏi giữa video sẽ bị bỏ.
                    </span>
                  )}
                </label>
              </div>
            ) : null}
            <div className="flex flex-col gap-1.5 rounded-xl bg-subtle p-3.5 text-[13px] leading-5 text-text-secondary">
              <p>
                Được sao chép: thông tin khóa, chương và bài, cấu hình quiz, mốc câu hỏi giữa
                video, học liệu.
              </p>
              <p>Không sao chép: người học, lượt làm, kỳ thi, chứng chỉ đã cấp.</p>
            </div>
            <p className="text-[13px] leading-5 text-muted-foreground">
              Khóa mới ở trạng thái Bản nháp, bạn là giảng viên phụ trách.
            </p>
            {duplicate.isError ? (
              <p role="alert" className="text-[13px] leading-5 text-primary-700">
                {errorMessage(duplicate.error)}
              </p>
            ) : null}
          </DialogBody>
          <DialogFooter>
            <DialogClose asChild>
              <Button
                type="button"
                variant="outline"
                size="m"
                className="border-input bg-surface"
                disabled={duplicate.isPending}
              >
                Hủy
              </Button>
            </DialogClose>
            <Button type="submit" size="m" disabled={duplicate.isPending}>
              {duplicate.isPending ? 'Đang nhân bản…' : 'Nhân bản'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
