import { useId, useState } from 'react'

import { SegmentedControl } from '@/components/app/SegmentedControl'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogBody,
  DialogClose,
  DialogContent,
  DialogFooter,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { FormField } from '@/features/auth/FormField'
import { type CourseMessageInput, useSendCourseNotification } from '@/features/notifications/api'
import { errorMessage } from '@/lib/problem'

export type Audience = NonNullable<CourseMessageInput['audience']>

const AUDIENCES: { value: Audience; label: string }[] = [
  { value: 'ALL', label: 'Tất cả' },
  { value: 'NOT_COMPLETED', label: 'Chưa hoàn thành' },
  { value: 'OVERDUE', label: 'Quá hạn' },
]

/** "Gửi thông báo" (UC-15, course learners tab): lands in the learners' "Thông báo". */
export function NotifyDialog({
  courseId,
  onClose,
  audience: initial = 'ALL',
  title: titleText = 'Gửi thông báo',
  department,
  draft,
}: {
  courseId: string
  onClose: () => void
  /** Who is chosen first: a reminder of the report starts with the overdue. */
  audience?: Audience
  title?: string
  /** Only the people of this very department, not of those below it. */
  department?: { id: string; name: string }
  /** What is written already, to be changed or sent as it is. */
  draft?: { title: string; body: string }
}) {
  const uid = useId()
  const send = useSendCourseNotification(courseId)
  const [title, setTitle] = useState(draft?.title ?? '')
  const [body, setBody] = useState(draft?.body ?? '')
  const [audience, setAudience] = useState<Audience>(initial)

  if (send.data) {
    return (
      <Dialog open onOpenChange={(open) => !open && onClose()}>
        <DialogContent
          title={send.data.sent ? `Đã gửi tới ${send.data.sent} người học` : 'Không có ai nhận'}
          className="w-[480px]"
        >
          <DialogBody>
            <p className="text-sm leading-[21px] text-text-secondary">
              {send.data.sent
                ? 'Người học thấy thông báo trong mục “Thông báo”.'
                : 'Không có người học nào thuộc nhóm đã chọn.'}
            </p>
          </DialogBody>
          <DialogFooter>
            <Button size="m" onClick={onClose}>
              Xong
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    )
  }

  const blank = title.trim() === ''
  return (
    <Dialog open onOpenChange={(open) => !open && !send.isPending && onClose()}>
      <DialogContent title={titleText} className="w-[560px]">
        <DialogBody>
          <div className="flex flex-col gap-1.5">
            <span className="text-sm leading-[21px] font-semibold">Gửi tới</span>
            <SegmentedControl
              label="Người nhận"
              options={AUDIENCES.map((a) => ({ ...a, content: a.label }))}
              value={audience}
              onChange={setAudience}
              itemClassName="px-3 text-sm font-medium aria-pressed:font-semibold"
            />
            <p className="text-[13px] leading-5 text-muted-foreground">
              {department ? `Chỉ người thuộc ${department.name}. ` : null}
              Người đã bị gỡ khỏi khóa không nhận được.
            </p>
          </div>
          <FormField id={`${uid}-title`} label="Tiêu đề">
            <Input
              id={`${uid}-title`}
              value={title}
              maxLength={200}
              onChange={(e) => setTitle(e.target.value)}
            />
          </FormField>
          <FormField id={`${uid}-body`} label="Nội dung" hint={`${body.length}/1000`}>
            <Textarea
              id={`${uid}-body`}
              value={body}
              maxLength={1000}
              rows={5}
              aria-describedby={`${uid}-body-hint`}
              onChange={(e) => setBody(e.target.value)}
            />
          </FormField>
          {send.isError ? (
            <p role="alert" className="text-[13px] leading-5 text-primary-700">
              {errorMessage(send.error)}
            </p>
          ) : null}
        </DialogBody>
        <DialogFooter>
          <DialogClose asChild>
            <Button
              variant="outline"
              size="m"
              className="border-input bg-surface"
              disabled={send.isPending}
            >
              Hủy
            </Button>
          </DialogClose>
          <Button
            size="m"
            disabled={blank || send.isPending}
            onClick={() => 
              send.mutate({
                title: title.trim(),
                body: body.trim() || null,
                audience,
                departmentId: department?.id ?? null,
              })
            }
          >
            {send.isPending ? 'Đang gửi…' : 'Gửi thông báo'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
