import { useEffect, useState, type ReactNode } from 'react'
import { UploadCloud, type LucideIcon } from 'lucide-react'

import { ProgressBar } from '@/components/app/course/ProgressBar'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

import { sizeLabel } from './size'
import type { RunningUpload } from './useUpload'

export function DropZone({
  title,
  hint,
  button,
  onPick,
  onFile,
}: {
  title: string
  hint: string
  button: string
  onPick: () => void
  onFile: (file: File) => void
}) {
  const [over, setOver] = useState(false)
  return (
    <div
      onDragOver={(event) => {
        event.preventDefault()
        setOver(true)
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(event) => {
        event.preventDefault()
        setOver(false)
        const file = event.dataTransfer.files[0]
        if (file) onFile(file)
      }}
      className={cn(
        'flex flex-col items-center gap-3 rounded-xl border border-dashed border-input px-6 py-12 text-center transition-colors',
        over && 'border-primary bg-subtle',
      )}
    >
      <UploadCloud aria-hidden className="size-8 text-muted-foreground" />
      <div>
        <p className="text-sm leading-[21px] font-semibold">{title}</p>
        <p className="text-[13px] leading-5 text-muted-foreground">
          {hint}
        </p>
      </div>
      <Button type="button" size="s" onClick={onPick}>
        {button}
      </Button>
    </div>
  )
}

export function Card({ children }: { children: ReactNode }) {
  return <div className="flex flex-col gap-2.5 rounded-xl border px-3.5 py-3">{children}</div>
}

export function FileRow({
  Icon,
  name,
  detail,
  children,
}: {
  Icon: LucideIcon
  name: string
  detail: ReactNode
  children?: ReactNode
}) {
  return (
    <div className="flex flex-wrap items-center gap-2.5">
      <Icon aria-hidden className="size-5 shrink-0" />
      <div className="min-w-40 flex-1">
        <p className="truncate text-sm leading-[21px] font-semibold" title={name}>
          {name}
        </p>
        <p className="text-[13px] leading-5 text-muted-foreground">{detail}</p>
      </div>
      {children}
    </div>
  )
}

/** What is happening to a file with its bar: uploading, then processing, in the same place. */
export function Stage({ title, detail, pct }: { title: string; detail?: string; pct: number }) {
  return (
    <div className="flex flex-col gap-1">
      <p role="status" className="text-[13px] leading-5 text-muted-foreground">
        <span className="font-semibold text-foreground">{title}</span>
        {detail ? ` · ${detail}` : null}
      </p>
      <ProgressBar label={title} pct={pct} />
    </div>
  )
}

/** "còn khoảng 3 phút", once there is enough to go by. */
function timeLeft({ file, sentBytes, startedAt }: RunningUpload, now: number): string | null {
  const spent = (now - startedAt) / 1000
  if (spent < 5 || sentBytes === 0) return null
  const seconds = ((file.size - sentBytes) / sentBytes) * spent
  return seconds < 60 ? 'còn dưới 1 phút' : `còn khoảng ${Math.ceil(seconds / 60)} phút`
}

export function Uploading({
  Icon,
  upload,
  onCancel,
}: {
  Icon: LucideIcon
  upload: RunningUpload
  onCancel: () => void
}) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [])
  const { file, sentBytes, waiting } = upload
  const detail = waiting
    ? 'mất kết nối, sẽ tự tải tiếp khi có mạng'
    : [timeLeft(upload, now), 'giữ trang này mở'].filter(Boolean).join(' · ')
  return (
    <Card>
      <FileRow Icon={Icon} name={file.name} detail={sizeLabel(file.size)}>
        <Button type="button" variant="ghost" size="s" onClick={onCancel}>
          Hủy tải lên
        </Button>
      </FileRow>
      <Stage title="Đang tải lên" detail={detail} pct={(sentBytes / file.size) * 100} />
    </Card>
  )
}
