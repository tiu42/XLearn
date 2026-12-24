import { useRef, useState } from 'react'
import { ImagePlus } from 'lucide-react'

import coverPlaceholder from '@/assets/course/cover-placeholder.png'
import { Button } from '@/components/ui/button'

const TYPES = ['image/jpeg', 'image/png', 'image/webp']
const MAX_BYTES = 5 * 1024 * 1024
const MIN_WIDTH = 1280
const MIN_HEIGHT = 720

/** Why the file cannot be a cover, or null. The server checks again. */
async function problemOf(file: File): Promise<string | null> {
  if (!TYPES.includes(file.type)) return 'Chọn ảnh JPEG, PNG hoặc WebP.'
  if (file.size > MAX_BYTES) return 'Ảnh tối đa 5 MB.'
  try {
    const image = await createImageBitmap(file)
    const small = image.width < MIN_WIDTH || image.height < MIN_HEIGHT
    const size = `${image.width}×${image.height}`
    image.close()
    return small ? `Ảnh ${size} quá nhỏ, cần tối thiểu ${MIN_WIDTH}×${MIN_HEIGHT}.` : null
  } catch {
    return 'Không đọc được ảnh này. Chọn ảnh khác.'
  }
}

/** Figma 346:18949 "Ảnh bìa". The parent keeps the file until saving. */
export function CoverField({
  url,
  fallbackUrl,
  busy,
  onPick,
  onRemove,
}: {
  url: string | null
  /** Used instead while there is none: an exam takes its course's. */
  fallbackUrl?: string | null
  busy?: boolean
  onPick: (file: File) => void
  onRemove: () => void
}) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [problem, setProblem] = useState<string | null>(null)

  async function pick(file: File | undefined) {
    if (!file) return
    const found = await problemOf(file)
    setProblem(found)
    if (!found) onPick(file)
  }

  return (
    <div className="flex flex-col gap-3">
      <img
        src={url ?? fallbackUrl ?? coverPlaceholder}
        alt={url ? 'Ảnh bìa hiện tại' : fallbackUrl ? 'Ảnh bìa của khóa học' : 'Ảnh bìa mặc định'}
        className="aspect-video w-full rounded-xl border bg-subtle object-cover"
      />
      <input
        ref={inputRef}
        type="file"
        accept={TYPES.join(',')}
        aria-label="Tệp ảnh bìa"
        className="hidden"
        onChange={(e) => {
          void pick(e.target.files?.[0])
          e.target.value = '' // the same file can be chosen again
        }}
      />
      <div className="flex gap-2">
        <Button
          type="button"
          variant="outline"
          size="s"
          className="flex-1 border-input bg-surface"
          disabled={busy}
          onClick={() => inputRef.current?.click()}
        >
          <ImagePlus aria-hidden />
          {url ? 'Đổi ảnh' : 'Chọn ảnh'}
        </Button>
        {url ? (
          <Button
            type="button"
            variant="ghost"
            size="s"
            disabled={busy}
            onClick={() => {
              setProblem(null)
              onRemove()
            }}
          >
            Xóa ảnh
          </Button>
        ) : null}
      </div>
      {problem ? (
        <p role="alert" className="text-[13px] leading-5 text-destructive">
          {problem}
        </p>
      ) : null}
    </div>
  )
}
