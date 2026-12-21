import { useEffect, useRef, useState } from 'react'

import { ApiError, errorMessage } from '@/lib/problem'

import type { AuthoringLesson } from '../api'
import { useSetVideo } from './api'
import { persist, uploadVideo, type UploadProgress } from './upload'

const EXTENSIONS = ['.mp4', '.m4v', '.mov', '.webm', '.mkv']
const MAX_BYTES = 4 * 1024 ** 3

export const ACCEPT = EXTENSIONS.join(',')

/** Why the file cannot be the video, or null. The server checks again. */
function problemOf(file: File): string | null {
  const name = file.name.toLowerCase()
  if (!EXTENSIONS.some((extension) => name.endsWith(extension))) {
    return 'Chọn video MP4, MOV, WebM hoặc MKV.'
  }
  if (file.size === 0) return 'Tệp này trống. Chọn tệp khác.'
  if (file.size > MAX_BYTES) return 'Video tối đa 4 GB.'
  return null
}

export type RunningUpload = UploadProgress & { file: File; startedAt: number }

/** Uploads a video and gives it to the lesson. Leaving the page stops it. */
export function useVideoUpload(
  lesson: AuthoringLesson,
  onGiven: (lesson: AuthoringLesson) => void,
) {
  const [running, setRunning] = useState<RunningUpload | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const { mutateAsync: setVideo } = useSetVideo(lesson)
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
      const mediaId = await uploadVideo(file, mine.signal, show)
      onGiven(
        await persist(() => setVideo(mediaId), mine.signal, (waiting) => show({ waiting })),
      )
    } catch (error) {
      if (mine.signal.aborted) return
      setProblem(
        error instanceof ApiError || error instanceof TypeError
          ? errorMessage(error)
          : 'Không tải được video lên. Vui lòng thử lại.',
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
    start: (file: File) => void start(file),
    cancel: () => controller.current?.abort(),
  }
}
