import { useId, useState, type FormEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Check, Pencil, Plus, Trash2, X } from 'lucide-react'

import { ScrollArea } from '@/components/app/ScrollArea'
import { Button } from '@/components/ui/button'
import { Dialog, DialogBody, DialogContent } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { errorMessage } from '@/lib/problem'

import {
  topicsQuery,
  useCreateTopic,
  useDeleteTopic,
  useRenameTopic,
  type Bank,
  type Topic,
} from './api'

const MAX_NAME = 200

/** "Quản lý topic" (24/12/2026): every change is saved by itself. */
export function TopicsDialog({
  bank,
  onDeleted,
  onClose,
}: {
  bank: Bank
  onDeleted: (topicId: string) => void
  onClose: () => void
}) {
  const topics = useQuery(topicsQuery(bank))
  const [editing, setEditing] = useState<string | null>(null)
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        title="Quản lý topic"
        className="w-[560px]"
        onEscapeKeyDown={(event) => {
          if (editing === null) return
          event.preventDefault() // gives up the name, not the dialog
          setEditing(null)
        }}
      >
        <DialogBody className="pb-6">
          <p className="text-[13px] leading-5 text-muted-foreground">
            Tên mới áp dụng cho mọi câu hỏi, quiz và kỳ thi đang dùng topic. Chỉ xóa được topic
            không còn nơi nào dùng.
          </p>
          <AddTopic bank={bank} />
          {topics.isError && !topics.data ? (
            <div className="flex flex-col items-start gap-2">
              <p role="alert" className="text-[13px] leading-5 text-destructive">
                {errorMessage(topics.error)}
              </p>
              <Button variant="outline" size="s" onClick={() => void topics.refetch()}>
                Thử lại
              </Button>
            </div>
          ) : !topics.data ? (
            <p role="status" className="text-[13px] leading-5 text-muted-foreground">
              Đang tải topic…
            </p>
          ) : topics.data.length === 0 ? (
            <p className="rounded-xl border border-dashed px-6 py-8 text-center text-sm text-muted-foreground">
              Ngân hàng chưa có topic.
            </p>
          ) : (
            <ScrollArea className="max-h-[400px] overflow-hidden rounded-xl border">
              <ul aria-label="Topic" className="divide-y">
                {topics.data.map((topic) => (
                  <Row
                    key={topic.id}
                    bank={bank}
                    topic={topic}
                    editing={editing === topic.id}
                    onEditing={(on) => setEditing(on ? topic.id : null)}
                    onDeleted={() => onDeleted(topic.id)}
                  />
                ))}
              </ul>
            </ScrollArea>
          )}
        </DialogBody>
      </DialogContent>
    </Dialog>
  )
}

function AddTopic({ bank }: { bank: Bank }) {
  const id = useId()
  const create = useCreateTopic(bank)
  const [name, setName] = useState('')
  function submit(event: FormEvent) {
    event.preventDefault()
    if (create.isPending || !name.trim()) return
    create.mutate(name.trim(), { onSuccess: () => setName('') })
  }
  return (
    <form noValidate onSubmit={submit}>
      <div className="flex items-center gap-2">
        <Input
          aria-label="Tên topic mới"
          placeholder="Tên topic mới"
          value={name}
          maxLength={MAX_NAME}
          aria-invalid={create.isError}
          aria-describedby={create.isError ? id : undefined}
          onChange={(event) => {
            setName(event.target.value)
            create.reset()
          }}
        />
        <Button type="submit" size="m" disabled={create.isPending || !name.trim()}>
          <Plus aria-hidden />
          Thêm topic
        </Button>
      </div>
      {create.isError ? <RowError id={id}>{errorMessage(create.error)}</RowError> : null}
    </form>
  )
}

function RowError({ id, children }: { id: string; children: string }) {
  return (
    <p id={id} role="alert" className="mt-1.5 text-[13px] leading-5 text-destructive">
      {children}
    </p>
  )
}

function Row({
  bank,
  topic,
  editing,
  onEditing,
  onDeleted,
}: {
  bank: Bank
  topic: Topic
  editing: boolean
  onEditing: (editing: boolean) => void
  onDeleted: () => void
}) {
  const id = useId()
  const remove = useDeleteTopic(bank)
  const kept =
    topic.questionCount > 0 ? `Còn ${topic.questionCount} câu hỏi nên chưa xóa được.` : undefined
  return (
    <li className="px-4 py-2.5">
      {editing ? (
        <Rename bank={bank} topic={topic} onDone={() => onEditing(false)} />
      ) : (
        <div className="flex items-center gap-3">
          <span className="min-w-0 flex-1 text-sm leading-[21px] font-semibold wrap-anywhere">
            {topic.name}
          </span>
          <span className="shrink-0 text-[13px] leading-5 text-muted-foreground">
            {topic.questionCount} câu hỏi
          </span>
          <div className="flex shrink-0">
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={`Đổi tên ${topic.name}`}
              title="Đổi tên"
              onClick={() => {
                remove.reset()
                onEditing(true)
              }}
            >
              <Pencil aria-hidden />
            </Button>
            {/* Not `disabled`: it could then neither be reached nor tell why. */}
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={`Xóa ${topic.name}`}
              title={kept ?? 'Xóa'}
              aria-disabled={kept !== undefined || remove.isPending}
              aria-describedby={kept ? `${id}-kept` : undefined}
              className="aria-disabled:cursor-not-allowed aria-disabled:opacity-40"
              onClick={() => {
                if (kept || remove.isPending) return
                remove.mutate(topic.id, { onSuccess: onDeleted })
              }}
            >
              <Trash2 aria-hidden />
            </Button>
            {kept ? (
              <span id={`${id}-kept`} className="sr-only">
                {kept}
              </span>
            ) : null}
          </div>
        </div>
      )}
      {remove.isError && !editing ? (
        <RowError id={`${id}-error`}>{errorMessage(remove.error)}</RowError>
      ) : null}
    </li>
  )
}

function Rename({ bank, topic, onDone }: { bank: Bank; topic: Topic; onDone: () => void }) {
  const id = useId()
  const rename = useRenameTopic(bank)
  const [name, setName] = useState(topic.name)
  function submit(event: FormEvent) {
    event.preventDefault()
    const next = name.trim()
    if (rename.isPending || !next) return
    if (next === topic.name) return onDone()
    rename.mutate({ id: topic.id, name: next }, { onSuccess: onDone })
  }
  return (
    <form noValidate onSubmit={submit}>
      <div className="flex items-center gap-1">
        <Input
          autoFocus
          className="mr-1 h-9"
          aria-label={`Tên mới của ${topic.name}`}
          value={name}
          maxLength={MAX_NAME}
          aria-invalid={rename.isError}
          aria-describedby={rename.isError ? id : undefined}
          onChange={(event) => {
            setName(event.target.value)
            rename.reset()
          }}
        />
        <Button
          type="submit"
          variant="ghost"
          size="icon"
          aria-label="Lưu tên"
          title="Lưu"
          disabled={rename.isPending || !name.trim()}
        >
          <Check aria-hidden />
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          aria-label="Hủy đổi tên"
          title="Hủy"
          disabled={rename.isPending}
          onClick={onDone}
        >
          <X aria-hidden />
        </Button>
      </div>
      {rename.isError ? <RowError id={id}>{errorMessage(rename.error)}</RowError> : null}
    </form>
  )
}
