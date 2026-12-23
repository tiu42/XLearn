const SIZE = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 1 })

/** "1,2 MB", "340 KB" (Figma 318:17999). */
export function fileSize(bytes: number): string {
  if (bytes < 1024 ** 2) return `${Math.max(1, Math.round(bytes / 1024))} KB`
  return `${SIZE.format(bytes / 1024 ** 2)} MB`
}

export const ATTACHMENT_EXTENSIONS = [
  '.pdf',
  '.doc',
  '.docx',
  '.xls',
  '.xlsx',
  '.ppt',
  '.pptx',
  '.txt',
  '.csv',
  '.zip',
  '.png',
  '.jpg',
  '.jpeg',
  '.webp',
]
export const MAX_ATTACHMENT_BYTES = 100 * 1024 ** 2
export const MAX_ATTACHMENTS = 30

export function attachmentProblem(file: File): string | null {
  const name = file.name.toLowerCase()
  if (!ATTACHMENT_EXTENSIONS.some((extension) => name.endsWith(extension))) {
    return 'Chọn tệp PDF, Word, Excel, PowerPoint, TXT, CSV, ZIP hoặc ảnh.'
  }
  if (file.size === 0) return 'Tệp này trống. Chọn tệp khác.'
  if (file.size > MAX_ATTACHMENT_BYTES) return 'Tệp đính kèm tối đa 100 MB.'
  return null
}
