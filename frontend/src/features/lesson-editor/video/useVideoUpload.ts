import type { AuthoringLesson } from '../api'
import { useUpload } from '../upload/useUpload'
import { useSetVideo } from './api'

const EXTENSIONS = ['.mp4', '.m4v', '.mov', '.webm', '.mkv']
const MAX_BYTES = 4 * 1024 ** 3

export const ACCEPT = EXTENSIONS.join(',')

function problemOf(file: File): string | null {
  const name = file.name.toLowerCase()
  if (!EXTENSIONS.some((extension) => name.endsWith(extension))) {
    return 'Chọn video MP4, MOV, WebM hoặc MKV.'
  }
  if (file.size === 0) return 'Tệp này trống. Chọn tệp khác.'
  if (file.size > MAX_BYTES) return 'Video tối đa 4 GB.'
  return null
}

export function useVideoUpload(
  lesson: AuthoringLesson,
  onGiven: (lesson: AuthoringLesson) => void,
) {
  const { mutateAsync: setVideo } = useSetVideo(lesson)
  return useUpload({
    problemOf,
    give: async (mediaId) => onGiven(await setVideo(mediaId)),
    failed: 'Không tải được video lên. Vui lòng thử lại.',
  })
}
