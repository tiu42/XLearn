import { useEffect, useRef, useState } from 'react'

import { ApiError, errorMessage } from '@/lib/problem'

import { persist, uploadFile, type UploadProgress } from './upload'

export type RunningUpload = UploadProgress & { file: File; startedAt: number }

/** Uploads a file and gives it to the lesson. Leaving the page stops it. */
export function useUpload({
  problemOf,
  give,
  failed,
  purpose,
}: {
  /** Why the file cannot be used, or null. The server checks again. */
  problemOf: (file: File) => string | null
  /** With the id of the uploaded file. */
  give: (mediaId: string) => Promise<unknown>
  failed: string
  purpose?: 'LESSON_MEDIA' | 'ATTACHMENT'
}) {
  const [running, setRunning] = useState<RunningUpload | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const controller = useRef<AbortController | null>(null)
  useEffect(() => () => controller.current?.abort(), [])

  async function start(file: File) {
    const found = problemOf(file)
    setProblem(found)
    if (found || controller.current) return
    const mine = new AbortController()
    controller.current = mine
    setRunning({ file, startedAt: Date.now(), sentBytes: 0, waiting: false })
    try {
      const show = (progress: Partial<UploadProgress>) => {
        if (!mine.signal.aborted) setRunning((now) => now && { ...now, ...progress })
      }
      const mediaId = await uploadFile(file, mine.signal, show, purpose)
      await persist(() => give(mediaId), mine.signal, (waiting) => show({ waiting }))
    } catch (error) {
      if (mine.signal.aborted) return
      setProblem(
        error instanceof ApiError || error instanceof TypeError ? errorMessage(error) : failed,
      )
    } finally {
      if (controller.current === mine) {
        controller.current = null
        setRunning(null)
      }
    }
  }

  return {
    running,
    problem,
    clearProblem: () => setProblem(null),
    start: (file: File) => void start(file),
    cancel: () => controller.current?.abort(),
  }
}

export type Upload = ReturnType<typeof useUpload>
