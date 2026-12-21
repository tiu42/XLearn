import { useId, useState } from 'react'
import { Ellipsis, Pencil, Plus, Trash2 } from 'lucide-react'

import {
  AlertDialog,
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
import { Input } from '@/components/ui/input'
import { FormField } from '@/features/auth/FormField'
import { errorMessage } from '@/lib/problem'
import { cn } from '@/lib/utils'

import { useDeleteTopic, useSaveTopic, type Topic } from './api'

const ROW =
  'flex min-h-10 w-full min-w-0 items-center justify-between gap-2 rounded-lg px-3 py-2 text-left text-sm outline-none hover:bg-subtle focus-visible:ring-3 focus-visible:ring-ring/50 aria-pressed:bg-subtle aria-pressed:font-semibold'

/** The topics of the course beside its questions (Figma 341:16864). */
export function TopicPanel({
  courseId,
  topics,
  value,
  onChange,
}: {
  courseId: string
  topics: Topic[]
  value: string | undefined
  onChange: (topicId: string | undefined) => void
}) {
  const [naming, setNaming] = useState<Topic | 'new' | null>(null)
  const [deleting, setDeleting] = useState<Topic | null>(null)
  return (
    <section aria-label="Topic" className="rounded-2xl border bg-card p-3">
      <div className="mb-1 flex items-center justify-between gap-2 pl-3">
        <h2 className="text-sm font-semibold">Topic</h2>
        <Button variant="ghost" size="sm" onClick={() => setNaming('new')}>
          <Plus aria-hidden />
          Thêm
        </Button>
      </div>
      <button
        type="button"
        className={ROW}
        aria-pressed={value === undefined}
        onClick={() => onChange(undefined)}
      >
        Tất cả câu hỏi
      </button>
      <ul>
        {topics.map((topic) => (
          <li key={topic.id} className="flex items-center gap-1">
            <button
              type="button"
              className={cn(ROW, 'flex-1')}
              aria-pressed={value === topic.id}
              onClick={() => onChange(topic.id)}
            >
              <span className="wrap-anywhere">{topic.name}</span>
              <span className="text-xs font-medium text-muted-foreground">
                {topic.questionCount}
                <span className="sr-only"> câu</span>
              </span>
            </button>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="ghost" size="icon" aria-label={`Thao tác với topic ${topic.name}`}>
                  <Ellipsis />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-44">
                <DropdownMenuItem className="gap-2.5 px-2.5 py-2" onSelect={() => setNaming(topic)}>
                  <Pencil />
                  Đổi tên
                </DropdownMenuItem>
                <DropdownMenuItem
                  variant="destructive"
                  className="gap-2.5 px-2.5 py-2"
                  onSelect={() => setDeleting(topic)}
                >
                  <Trash2 />
                  Xóa
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </li>
        ))}
      </ul>
      {naming ? (
        <NameDialog
          courseId={courseId}
          topic={naming === 'new' ? null : naming}
          onClose={() => setNaming(null)}
        />
      ) : null}
      {deleting ? (
        <DeleteDialog
          courseId={courseId}
          topic={deleting}
          onClose={() => setDeleting(null)}
          onDeleted={() => {
            if (value === deleting.id) onChange(undefined)
            setDeleting(null)
          }}
        />
      ) : null}
    </section>
  )
}

function NameDialog({
  courseId,
  topic,
  onClose,
}: {
  courseId: string
  topic: Topic | null
  onClose: () => void
}) {
  const id = useId()
  const save = useSaveTopic(courseId)
  const [name, setName] = useState(topic?.name ?? '')
  const [empty, setEmpty] = useState(false)
  const error = empty ? 'Nhập tên topic.' : save.error ? errorMessage(save.error) : undefined
  return (
    <Dialog open onOpenChange={(open) => !open && !save.isPending && onClose()}>
      <DialogContent title={topic ? 'Đổi tên topic' : 'Thêm topic'} className="w-[440px]">
        <form
          noValidate
          onSubmit={(event) => {
            event.preventDefault()
            if (!name.trim()) return setEmpty(true)
            save.mutate({ id: topic?.id ?? null, name: name.trim() }, { onSuccess: onClose })
          }}
        >
          <DialogBody>
            <FormField id={id} label="Tên topic" error={error}>
              <Input
                id={id}
                value={name}
                maxLength={200}
                aria-invalid={Boolean(error)}
                aria-describedby={error ? `${id}-error` : undefined}
                onChange={(event) => {
                  setName(event.target.value)
                  setEmpty(false)
                  save.reset()
                }}
              />
            </FormField>
          </DialogBody>
          <DialogFooter>
            <DialogClose asChild>
              <Button
                type="button"
                variant="outline"
                size="m"
                className="border-input bg-surface"
                disabled={save.isPending}
              >
                Hủy
              </Button>
            </DialogClose>
            <Button type="submit" size="m" disabled={save.isPending}>
              {save.isPending ? 'Đang lưu…' : 'Lưu'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function DeleteDialog({
  courseId,
  topic,
  onClose,
  onDeleted,
}: {
  courseId: string
  topic: Topic
  onClose: () => void
  onDeleted: () => void
}) {
  const remove = useDeleteTopic(courseId)
  return (
    <AlertDialog open onOpenChange={(open) => !open && !remove.isPending && onClose()}>
      <AlertDialogContent>
        <AlertDialogTitle>Xóa topic “{topic.name}”?</AlertDialogTitle>
        <AlertDialogDescription>
          Chỉ xóa được topic không còn câu hỏi, quiz hay kỳ thi nào dùng.
        </AlertDialogDescription>
        {remove.error ? (
          <p role="alert" className="text-[13px] leading-5 text-destructive">
            {errorMessage(remove.error)}
          </p>
        ) : null}
        <AlertDialogFooter>
          <Button
            variant="outline"
            size="m"
            className="border-input bg-surface"
            disabled={remove.isPending}
            onClick={onClose}
          >
            Hủy
          </Button>
          <Button
            size="m"
            disabled={remove.isPending}
            onClick={() => remove.mutate(topic.id, { onSuccess: onDeleted })}
          >
            {remove.isPending ? 'Đang xóa…' : 'Xóa topic'}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
