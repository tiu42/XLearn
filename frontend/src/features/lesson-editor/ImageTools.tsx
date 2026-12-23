import { useId, useRef, useState } from 'react'
import { useEditorState, type Editor } from '@tiptap/react'
import { ImagePlus, Loader2 } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { FormField } from '@/features/auth/FormField'
import { errorMessage } from '@/lib/problem'

import { uploadLessonImage } from './api'

const TYPES = ['image/png', 'image/jpeg', 'image/webp', 'image/gif']
const MAX_BYTES = 10 * 1024 ** 2

/** "Chèn ảnh": uploads the file, then puts the image where the cursor is. */
export function InsertImageTool({
  editor,
  lessonId,
  onProblem,
}: {
  editor: Editor
  lessonId: string
  onProblem: (problem: string | null) => void
}) {
  const input = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)

  async function insert(file: File) {
    if (!TYPES.includes(file.type)) return onProblem('Chọn ảnh PNG, JPEG, WebP hoặc GIF.')
    if (file.size > MAX_BYTES) return onProblem('Ảnh tối đa 10 MB.')
    onProblem(null)
    setBusy(true)
    try {
      const image = await uploadLessonImage(lessonId, file)
      editor
        .chain()
        .focus()
        .insertContent({
          type: 'image',
          attrs: {
            mediaId: image.mediaId,
            src: image.url,
            width: image.width,
            height: image.height,
            alt: file.name.replace(/\.[^.]+$/, ''),
          },
        })
        .run()
    } catch (error) {
      onProblem(errorMessage(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <Button
        type="button"
        variant="ghost"
        size="icon-lg"
        title="Chèn ảnh"
        aria-label={busy ? 'Đang tải ảnh lên' : 'Chèn ảnh'}
        disabled={busy}
        className="text-text-secondary"
        onMouseDown={(e) => e.preventDefault()}
        onClick={() => input.current?.click()}
      >
        {busy ? <Loader2 aria-hidden className="animate-spin" /> : <ImagePlus aria-hidden />}
      </Button>
      <input
        ref={input}
        type="file"
        hidden
        accept={TYPES.join(',')}
        onChange={(event) => {
          const file = event.target.files?.[0]
          event.target.value = ''
          if (file) void insert(file)
        }}
      />
    </>
  )
}

/** Under the toolbar while an image is selected: its description, or taking it out. */
export function SelectedImageTools({ editor }: { editor: Editor }) {
  const id = useId()
  const [open, setOpen] = useState(false)
  const [alt, setAlt] = useState('')
  const selected = useEditorState({ editor, selector: ({ editor: e }) => e.isActive('image') })
  if (!selected) return null

  function apply() {
    editor.chain().focus().updateAttributes('image', { alt: alt.trim() }).run()
    setOpen(false)
  }

  return (
    <div role="group" aria-label="Ảnh" className="mt-1 flex w-full flex-wrap gap-0.5 border-t pt-1">
      <Popover
        open={open}
        onOpenChange={(next) => {
          if (next) setAlt(String(editor.getAttributes('image').alt ?? ''))
          setOpen(next)
        }}
      >
        <PopoverTrigger asChild>
          <Button type="button" variant="ghost" className="text-[13px] text-text-secondary">
            Mô tả ảnh
          </Button>
        </PopoverTrigger>
        <PopoverContent
          align="start"
          className="w-80 gap-3 p-4"
          onCloseAutoFocus={(e) => {
            e.preventDefault()
            editor.commands.focus()
          }}
        >
          <FormField id={id} label="Mô tả ảnh (cho người không xem được ảnh)">
            <Input
              id={id}
              value={alt}
              maxLength={300}
              onChange={(e) => setAlt(e.target.value)}
              onKeyDown={(e) => {
                if (e.key !== 'Enter') return
                e.preventDefault() // the page's form is around it
                apply()
              }}
            />
          </FormField>
          <div className="flex justify-end">
            <Button type="button" size="lg" onClick={apply}>
              Lưu mô tả
            </Button>
          </div>
        </PopoverContent>
      </Popover>
      <Button
        type="button"
        variant="ghost"
        className="text-[13px] text-text-secondary"
        onMouseDown={(e) => e.preventDefault()}
        onClick={() => editor.chain().focus().deleteSelection().run()}
      >
        Xóa ảnh
      </Button>
    </div>
  )
}
