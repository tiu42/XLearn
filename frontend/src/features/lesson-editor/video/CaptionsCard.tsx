import { useRef, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Captions } from 'lucide-react'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { refreshContent } from '@/features/authoring/outline/api'
import { api } from '@/lib/api'
import { errorMessage, toApiError } from '@/lib/problem'

import type { AuthoringLesson } from '../api'
import { Card, FileRow } from '../upload/parts'
import type { MediaAsset } from './api'

type CaptionsInfo = NonNullable<MediaAsset['captions']>

const MAX_BYTES = 2 * 1024 ** 2

/**
 * The captions of the video the editor shows (WebVTT or SRT). Saved by themselves: those of the
 * published video reach learners at once, those of a new video come with it.
 */
export function CaptionsCard({ lesson, initial }: { lesson: AuthoringLesson; initial: CaptionsInfo | null }) {
  const queryClient = useQueryClient()
  const input = useRef<HTMLInputElement>(null)
  const [info, setInfo] = useState(initial)
  const [problem, setProblem] = useState<string | null>(null)
  const params = { path: { lessonId: lesson.id } }
  const save = useMutation({
    mutationFn: async (file: File | null) => {
      const { data, error, response } = file
        ? await api.PUT('/lessons/{lessonId}/captions', {
            params: { ...params, query: { fileName: file.name } },
            // The file itself is the body; the generated type for binary is string.
            body: (await file.text()) as unknown as string,
            bodySerializer: (body) => body,
            headers: { 'Content-Type': 'text/plain; charset=utf-8' },
          })
        : await api.DELETE('/lessons/{lessonId}/captions', { params })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: (data) => {
      setInfo(data.video?.captions ?? null)
      refreshContent(queryClient)
    },
    onError: (error) => setProblem(errorMessage(error)),
  })

  function pick(file: File) {
    const name = file.name.toLowerCase()
    if (!name.endsWith('.vtt') && !name.endsWith('.srt')) {
      return setProblem('Chọn tệp phụ đề WebVTT (.vtt) hoặc SRT (.srt).')
    }
    if (file.size > MAX_BYTES) return setProblem('Tệp phụ đề tối đa 2 MB.')
    setProblem(null)
    save.mutate(file)
  }

  return (
    <Card>
      <FileRow
        Icon={Captions}
        name={info ? (info.fileName ?? 'Phụ đề') : 'Phụ đề'}
        detail={
          info
            ? `${info.cueCount} dòng · người học bật bằng nút CC`
            : 'Chưa có. Tải tệp .vtt hoặc .srt (UTF-8) để người học bật phụ đề.'
        }
      >
        {info ? (
          <Button
            type="button"
            variant="ghost"
            size="s"
            disabled={save.isPending}
            onClick={() => {
              setProblem(null)
              save.mutate(null)
            }}
          >
            Xóa phụ đề
          </Button>
        ) : null}
        <Button
          type="button"
          variant="ghost"
          size="s"
          disabled={save.isPending}
          onClick={() => input.current?.click()}
        >
          {info ? 'Thay tệp' : 'Tải phụ đề'}
        </Button>
      </FileRow>
      <input
        ref={input}
        type="file"
        accept=".vtt,.srt,text/vtt"
        aria-label="Tệp phụ đề"
        className="sr-only"
        tabIndex={-1}
        onChange={(event) => {
          const file = event.target.files?.[0]
          event.target.value = ''
          if (file) pick(file)
        }}
      />
      {problem ? (
        <Alert variant="warning" onDismiss={() => setProblem(null)}>
          <AlertDescription className="text-[13px] leading-5">{problem}</AlertDescription>
        </Alert>
      ) : null}
    </Card>
  )
}
