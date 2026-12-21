import type { AuthoringLesson } from '../api'
import { useUpload } from '../upload/useUpload'
import { useSetSlides } from './api'

export const ACCEPT = '.pptx,.pdf'
const MAX_BYTES = 50 * 1024 ** 2

function problemOf(file: File): string | null {
  const name = file.name.toLowerCase()
  if (name.endsWith('.ppt')) return 'Tệp .ppt đời cũ không dùng được. Lưu lại thành PPTX hoặc PDF.'
  if (!name.endsWith('.pptx') && !name.endsWith('.pdf')) return 'Chọn tệp PPTX hoặc PDF.'
  if (file.size === 0) return 'Tệp này trống. Chọn tệp khác.'
  if (file.size > MAX_BYTES) return 'Tệp tối đa 50 MB.'
  return null
}

export function useSlideUpload(lesson: AuthoringLesson) {
  const { mutateAsync: setSlides } = useSetSlides(lesson)
  return useUpload({
    problemOf,
    give: setSlides,
    failed: 'Không tải được tệp lên. Vui lòng thử lại.',
  })
}
