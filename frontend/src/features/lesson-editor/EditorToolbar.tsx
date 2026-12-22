import { useId, useState, type ReactNode } from 'react'
import { useEditorState, type Editor } from '@tiptap/react'
import {
  Bold,
  Code,
  Heading2,
  Heading3,
  Italic,
  Lightbulb,
  Link2,
  List,
  ListOrdered,
  Redo2,
  SquareCode,
  Table2,
  TriangleAlert,
  Underline,
  Undo2,
  type LucideIcon,
} from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { FormField } from '@/features/auth/FormField'

import { isAllowedLink } from './extensions'
import { InsertImageTool, SelectedImageTools } from './ImageTools'

/** Figma 318:19455, without the buttons for what is not built yet (video, AI). */
export function EditorToolbar({
  editor,
  lessonId,
  onProblem,
}: {
  editor: Editor
  lessonId: string
  onProblem: (problem: string | null) => void
}) {
  const state = useEditorState({
    editor,
    selector: ({ editor: e }) => ({
      bold: e.isActive('bold'),
      italic: e.isActive('italic'),
      underline: e.isActive('underline'),
      code: e.isActive('code'),
      h2: e.isActive('heading', { level: 2 }),
      h3: e.isActive('heading', { level: 3 }),
      bulletList: e.isActive('bulletList'),
      orderedList: e.isActive('orderedList'),
      codeBlock: e.isActive('codeBlock'),
      note: e.isActive('callout', { variant: 'note' }),
      example: e.isActive('callout', { variant: 'example' }),
      table: e.isActive('table'),
      canUndo: e.can().undo(),
      canRedo: e.can().redo(),
      canNote: e.can().toggleCallout('note'),
      canExample: e.can().toggleCallout('example'),
    }),
  })
  const run = () => editor.chain().focus()

  return (
    <div className="sticky top-0 z-20 -mx-1 bg-card px-1 py-2">
      <div
        role="toolbar"
        aria-label="Định dạng văn bản"
        className="flex flex-wrap items-center gap-0.5 rounded-xl border bg-surface p-1.5"
      >
        <Tool label="Đậm (Ctrl+B)" Icon={Bold} on={state.bold} onClick={() => run().toggleBold().run()} />
        <Tool
          label="Nghiêng (Ctrl+I)"
          Icon={Italic}
          on={state.italic}
          onClick={() => run().toggleItalic().run()}
        />
        <Tool
          label="Gạch chân (Ctrl+U)"
          Icon={Underline}
          on={state.underline}
          onClick={() => run().toggleUnderline().run()}
        />
        <Tool label="Mã trong dòng" Icon={Code} on={state.code} onClick={() => run().toggleCode().run()} />
        <LinkTool editor={editor} />
        <Separator />
        <Tool
          label="Tiêu đề lớn"
          Icon={Heading2}
          on={state.h2}
          onClick={() => run().toggleHeading({ level: 2 }).run()}
        />
        <Tool
          label="Tiêu đề nhỏ"
          Icon={Heading3}
          on={state.h3}
          onClick={() => run().toggleHeading({ level: 3 }).run()}
        />
        <Tool
          label="Danh sách"
          Icon={List}
          on={state.bulletList}
          onClick={() => run().toggleBulletList().run()}
        />
        <Tool
          label="Danh sách đánh số"
          Icon={ListOrdered}
          on={state.orderedList}
          onClick={() => run().toggleOrderedList().run()}
        />
        <Separator />
        <Tool
          label="Khung lưu ý"
          Icon={TriangleAlert}
          on={state.note}
          disabled={!state.canNote}
          onClick={() => run().toggleCallout('note').run()}
        />
        <Tool
          label="Khung ví dụ"
          Icon={Lightbulb}
          on={state.example}
          disabled={!state.canExample}
          onClick={() => run().toggleCallout('example').run()}
        />
        <Tool
          label="Khối mã"
          Icon={SquareCode}
          on={state.codeBlock}
          onClick={() => run().toggleCodeBlock().run()}
        />
        <Tool
          label="Chèn bảng"
          Icon={Table2}
          disabled={state.table}
          onClick={() => run().insertTable({ rows: 3, cols: 3, withHeaderRow: true }).run()}
        />
        <InsertImageTool editor={editor} lessonId={lessonId} onProblem={onProblem} />
        <Separator />
        <Tool
          label="Hoàn tác (Ctrl+Z)"
          Icon={Undo2}
          disabled={!state.canUndo}
          onClick={() => run().undo().run()}
        />
        <Tool
          label="Làm lại (Ctrl+Y)"
          Icon={Redo2}
          disabled={!state.canRedo}
          onClick={() => run().redo().run()}
        />
        {state.table ? (
          <div
            role="group"
            aria-label="Bảng"
            className="mt-1 flex w-full flex-wrap gap-0.5 border-t pt-1"
          >
            <TextTool onClick={() => run().addRowAfter().run()}>Thêm hàng</TextTool>
            <TextTool onClick={() => run().addColumnAfter().run()}>Thêm cột</TextTool>
            <TextTool onClick={() => run().deleteRow().run()}>Xóa hàng</TextTool>
            <TextTool onClick={() => run().deleteColumn().run()}>Xóa cột</TextTool>
            <TextTool onClick={() => run().toggleHeaderRow().run()}>Hàng tiêu đề</TextTool>
            <TextTool onClick={() => run().deleteTable().run()}>Xóa bảng</TextTool>
          </div>
        ) : null}
        <SelectedImageTools editor={editor} />
      </div>
    </div>
  )
}

const Separator = () => <span aria-hidden className="mx-1 h-5 w-px bg-border" />

function Tool({
  label,
  Icon,
  on,
  disabled,
  onClick,
}: {
  label: string
  Icon: LucideIcon
  /** Leave out for a button that does not stay pressed. */
  on?: boolean
  disabled?: boolean
  onClick: () => void
}) {
  return (
    <Button
      type="button"
      variant="ghost"
      size="icon-lg"
      title={label}
      aria-label={label}
      aria-pressed={on}
      disabled={disabled}
      className="text-text-secondary aria-pressed:bg-subtle aria-pressed:text-foreground"
      // The selection in the text stays.
      onMouseDown={(e) => e.preventDefault()}
      onClick={onClick}
    >
      <Icon aria-hidden />
    </Button>
  )
}

function TextTool({ onClick, children }: { onClick: () => void; children: ReactNode }) {
  return (
    <Button
      type="button"
      variant="ghost"
      className="text-[13px] text-text-secondary"
      onMouseDown={(e) => e.preventDefault()}
      onClick={onClick}
    >
      {children}
    </Button>
  )
}

/** "congty.vn" is an address too. */
function toHref(typed: string): string {
  const text = typed.trim()
  if (/^[^\s@:/]+@[^\s@/]+$/.test(text)) return `mailto:${text}`
  return /^[a-z][a-z0-9+.-]*:/i.test(text) ? text : `https://${text}`
}

function LinkTool({ editor }: { editor: Editor }) {
  const id = useId()
  const [open, setOpen] = useState(false)
  const [address, setAddress] = useState('')
  const [error, setError] = useState<string>()
  const active = useEditorState({ editor, selector: ({ editor: e }) => e.isActive('link') })

  function show(next: boolean) {
    if (next) {
      setAddress(String(editor.getAttributes('link').href ?? ''))
      setError(undefined)
    }
    setOpen(next)
  }

  function apply() {
    const href = toHref(address)
    if (!address.trim() || !isAllowedLink(href)) {
      setError('Nhập địa chỉ web hoặc email.')
      return
    }
    const chain = editor.chain().focus().extendMarkRange('link')
    // Nothing selected: the address itself becomes the text.
    if (editor.state.selection.empty && !active) {
      chain
        .insertContent({
          type: 'text',
          text: address.trim(),
          marks: [{ type: 'link', attrs: { href } }],
        })
        .run()
    } else {
      chain.setLink({ href }).run()
    }
    setOpen(false)
  }

  return (
    <Popover open={open} onOpenChange={show}>
      <PopoverTrigger asChild>
        <Button
          type="button"
          variant="ghost"
          size="icon-lg"
          title="Liên kết"
          aria-label="Liên kết"
          aria-pressed={active}
          className="text-text-secondary aria-pressed:bg-subtle aria-pressed:text-foreground"
        >
          <Link2 aria-hidden />
        </Button>
      </PopoverTrigger>
      <PopoverContent
        align="start"
        className="w-80 gap-3 p-4"
        // Back to the text, not to the button.
        onCloseAutoFocus={(e) => {
          e.preventDefault()
          editor.commands.focus()
        }}
      >
        <FormField id={id} label="Địa chỉ liên kết" error={error}>
          <Input
            id={id}
            value={address}
            placeholder="https://…"
            aria-invalid={Boolean(error)}
            onChange={(e) => {
              setAddress(e.target.value)
              setError(undefined)
            }}
            onKeyDown={(e) => {
              if (e.key !== 'Enter') return
              e.preventDefault() // the page's form is around it
              apply()
            }}
          />
        </FormField>
        <div className="flex justify-end gap-2">
          {active ? (
            <Button
              type="button"
              variant="ghost"
              size="lg"
              onClick={() => {
                editor.chain().focus().extendMarkRange('link').unsetLink().run()
                setOpen(false)
              }}
            >
              Bỏ liên kết
            </Button>
          ) : null}
          <Button type="button" size="lg" onClick={apply}>
            Áp dụng
          </Button>
        </div>
      </PopoverContent>
    </Popover>
  )
}
