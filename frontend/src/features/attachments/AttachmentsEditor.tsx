import { useRef, useState } from 'react'
import { ArrowDown, ArrowUp, FileText, Paperclip, Trash2 } from 'lucide-react'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Card, Uploading } from '@/features/lesson-editor/upload/parts'
import { useUpload } from '@/features/lesson-editor/upload/useUpload'
import { errorMessage } from '@/lib/problem'

import type { Attachment } from './AttachmentList'
import {
  useSaveAttachments,
  type AttachmentItem,
  type AttachmentOwner,
  type SavedAttachments,
} from './api'
import { ATTACHMENT_EXTENSIONS, MAX_ATTACHMENTS, attachmentProblem, fileSize } from './format'

const items = (list: Attachment[]): AttachmentItem[] =>
  list.map((a) => ({ mediaId: a.mediaId, title: a.title }))

/**
 * The files of a course or a lesson (UC-16 step 2). Every change is saved by itself, so it
 * never mixes with the form around it.
 */
export function AttachmentsEditor({
  owner,
  initial,
  description,
  onSaved,
}: {
  owner: AttachmentOwner
  initial: Attachment[]
  description: string
  onSaved?: (saved: SavedAttachments) => void
}) {
  const [list, setList] = useState(initial)
  const save = useSaveAttachments(owner)
  const input = useRef<HTMLInputElement>(null)

  async function store(next: AttachmentItem[]) {
    const saved = await save.mutateAsync(next)
    setList(saved.attachments)
    onSaved?.(saved)
  }

  const upload = useUpload({
    problemOf: (file) =>
      list.length >= MAX_ATTACHMENTS
        ? `Tối đa ${MAX_ATTACHMENTS} tệp đính kèm.`
        : attachmentProblem(file),
    give: (mediaId) => store([...items(list), { mediaId }]),
    failed: 'Không tải được tệp lên. Vui lòng thử lại.',
    purpose: 'ATTACHMENT',
  })

  function change(next: AttachmentItem[]) {
    save.reset()
    void store(next).catch(() => {}) // the message comes from save.error
  }

  function move(index: number, by: -1 | 1) {
    const next = items(list)
    const [moved] = next.splice(index, 1)
    next.splice(index + by, 0, moved)
    change(next)
  }

  const problem = upload.problem ?? (save.error ? errorMessage(save.error) : null)
  return (
    <section aria-labelledby="attachments-title" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="attachments-title" className="text-base leading-6 font-semibold">
            Tài liệu đính kèm
          </h2>
          <p className="text-[13px] leading-5 text-muted-foreground">{description}</p>
        </div>
        <Button
          type="button"
          variant="outline"
          size="s"
          disabled={!!upload.running || save.isPending}
          onClick={() => input.current?.click()}
        >
          <Paperclip aria-hidden />
          Thêm tệp
        </Button>
        <input
          ref={input}
          type="file"
          hidden
          accept={ATTACHMENT_EXTENSIONS.join(',')}
          onChange={(event) => {
            const file = event.target.files?.[0]
            event.target.value = ''
            if (file) upload.start(file)
          }}
        />
      </div>
      {problem ? (
        <Alert
          variant="destructive"
          onDismiss={() => {
            upload.clearProblem()
            save.reset()
          }}
        >
          <AlertDescription>{problem}</AlertDescription>
        </Alert>
      ) : null}
      {upload.running ? (
        <Uploading Icon={FileText} upload={upload.running} onCancel={upload.cancel} />
      ) : null}
      {list.length === 0 && !upload.running ? (
        <p className="rounded-xl border border-dashed px-4 py-6 text-center text-[13px] leading-5 text-muted-foreground">
          Chưa có tệp nào. PDF, Word, Excel, PowerPoint, TXT, CSV, ZIP hoặc ảnh, tối đa 100 MB
          mỗi tệp.
        </p>
      ) : (
        <ul className="flex flex-col gap-2">
          {list.map((attachment, index) => (
            <li key={attachment.id}>
              <Card>
                <div className="flex flex-wrap items-center gap-2.5">
                  <FileText aria-hidden className="size-5 shrink-0" />
                  <div className="min-w-40 flex-1">
                    <TitleInput
                      attachment={attachment}
                      disabled={save.isPending}
                      onRename={(title) =>
                        change(
                          items(list).map((item, at) => (at === index ? { ...item, title } : item)),
                        )
                      }
                    />
                    <p className="mt-1 text-[13px] leading-5 text-muted-foreground">
                      {attachment.fileName ?? 'Tệp'} · {fileSize(attachment.sizeBytes)}
                    </p>
                  </div>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`Chuyển lên: ${attachment.title}`}
                    disabled={index === 0 || save.isPending}
                    onClick={() => move(index, -1)}
                  >
                    <ArrowUp aria-hidden />
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`Chuyển xuống: ${attachment.title}`}
                    disabled={index === list.length - 1 || save.isPending}
                    onClick={() => move(index, 1)}
                  >
                    <ArrowDown aria-hidden />
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`Gỡ ${attachment.title}`}
                    disabled={save.isPending}
                    onClick={() => change(items(list).filter((_, at) => at !== index))}
                  >
                    <Trash2 aria-hidden />
                  </Button>
                </div>
              </Card>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

/** Renamed on leaving the field or with Enter; an empty name goes back to the file name. */
function TitleInput({
  attachment,
  disabled,
  onRename,
}: {
  attachment: Attachment
  disabled: boolean
  onRename: (title: string | null) => void
}) {
  const [value, setValue] = useState(attachment.title)
  const commit = () => {
    const title = value.trim()
    if (title === attachment.title) return
    if (!title) setValue(attachment.fileName ?? attachment.title)
    onRename(title || null)
  }
  return (
    <Input
      value={value}
      maxLength={250}
      disabled={disabled}
      aria-label="Tên tài liệu"
      className="h-8"
      onChange={(event) => setValue(event.target.value)}
      onBlur={commit}
      onKeyDown={(event) => {
        if (event.key === 'Enter') {
          event.preventDefault()
          commit()
        }
      }}
    />
  )
}
