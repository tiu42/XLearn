import { EditorContent, useEditorState, type Editor } from '@tiptap/react'

import { cn } from '@/lib/utils'

import { EditorToolbar } from './EditorToolbar'
import './editor.css'

/** The text of a lesson. The page owns the editor: it saves and compares what is in it. */
export function TextEditor({ editor }: { editor: Editor }) {
  const isEmpty = useEditorState({ editor, selector: ({ editor: e }) => e.isEmpty })
  return (
    <div>
      <EditorToolbar editor={editor} />
      <EditorContent
        editor={editor}
        className={cn('mt-3 px-1 [&>.lesson-editor]:pb-6', isEmpty && 'lesson-editor-empty')}
      />
    </div>
  )
}
