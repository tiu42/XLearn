import { Download, FileText, Lock } from 'lucide-react'

import type { components } from '@/lib/api-client/client'
import { cn } from '@/lib/utils'

import { fileSize } from './format'

export type Attachment = components['schemas']['Attachment']

/**
 * Files to download, as the "Tài liệu đính kèm" card of Figma 318:17999. Without a link (not
 * joined yet) a row says why instead. Downloading never counts towards completion (UC-06 2a).
 */
export function AttachmentList({
  items,
  className,
}: {
  items: Attachment[]
  className?: string
}) {
  return (
    <ul className={cn('flex flex-col gap-1', className)}>
      {items.map((item) => (
        <li key={item.id}>
          <AttachmentRow item={item} />
        </li>
      ))}
    </ul>
  )
}

function AttachmentRow({ item }: { item: Attachment }) {
  const body = (
    <>
      <FileText aria-hidden className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
      <span className="min-w-0 flex-1">
        <span className="block text-sm leading-[21px] break-words">{item.title}</span>
        <span className="block text-xs leading-4 text-muted-foreground">
          {fileSize(item.sizeBytes)}
        </span>
      </span>
      {item.url ? (
        <Download aria-hidden className="mt-0.5 size-4 shrink-0 text-text-secondary" />
      ) : (
        <Lock aria-hidden className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
      )}
    </>
  )
  const box = 'flex items-start gap-3 rounded-lg px-2 py-2'
  if (!item.url) {
    return (
      <div className={box} title="Tham gia khóa học để tải tài liệu">
        {body}
      </div>
    )
  }
  return (
    <a
      href={item.url}
      download
      className={cn(
        box,
        'outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50',
      )}
      aria-label={`Tải ${item.title}, ${fileSize(item.sizeBytes)}`}
    >
      {body}
    </a>
  )
}
