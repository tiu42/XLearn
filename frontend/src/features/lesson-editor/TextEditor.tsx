import { useState } from 'react'
import { EditorContent, useEditorState, type Editor } from '@tiptap/react'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { cn } from '@/lib/utils'

import { EditorToolbar } from './EditorToolbar'
import './editor.css'

/** The text of a lesson. The page owns the editor: it saves and compares what is in it. */
export function TextEditor({ editor, lessonId }: { editor: Editor; lessonId: string }) {
  const isEmpty = useEditorState({ editor, selector: ({ editor: e }) => e.isEmpty })
  const [problem, setProblem] = useState<string | null>(null)
  return (
    <div>
      <EditorToolbar editor={editor} lessonId={lessonId} onProblem={setProblem} />
      {problem ? (
        <Alert variant="destructive" className="mt-2" onDismiss={() => setProblem(null)}>
          <AlertDescription>{problem}</AlertDescription>
        </Alert>
      ) : null}
      <EditorContent
        editor={editor}
        className={cn('mt-3 px-1 [&>.lesson-editor]:pb-6', isEmpty && 'lesson-editor-empty')}
      />
    </div>
  )
}
