import type { components } from '@/lib/api-client/client'

export type PublishChange = components['schemas']['PublishChange']

/** Names of the server's fields, as the forms call them. */
const FIELDS: Record<string, string> = {
  title: 'tên khóa',
  code: 'mã khóa',
  shortDescription: 'mô tả ngắn',
  description: 'mô tả chi tiết',
  categoryId: 'danh mục',
  level: 'cấp độ',
  estimatedMinutes: 'thời lượng',
  completionRule: 'điều kiện hoàn thành',
  finalExamId: 'kỳ thi cuối khóa',
  coverImageId: 'ảnh bìa',
  attachments: 'tài liệu đính kèm',
  isRequired: 'bắt buộc hay tùy chọn',
  prerequisiteLessonId: 'bài điều kiện',
}

const fieldNames = (change: PublishChange) =>
  change.fields.map((name) => FIELDS[name] ?? name).join(', ')

const TEXTS: Record<PublishChange['kind'], (change: PublishChange) => string> = {
  COURSE_INFO: (c) => `Sửa thông tin khóa: ${fieldNames(c)}`,
  MODULE_RENAMED: (c) => `Đổi tên chương “${c.previousTitle}” thành “${c.title}”`,
  MODULE_MOVED: (c) => `Đổi vị trí chương “${c.title}”`,
  LESSON_ADDED: (c) => `Thêm bài “${c.title}” vào chương “${c.moduleTitle}”`,
  LESSON_REMOVED: (c) =>
    `Xóa bài “${c.title}”` + (c.learnerCount ? ` (${c.learnerCount} người đã học)` : ''),
  LESSON_RENAMED: (c) => `Đổi tên bài “${c.previousTitle}” thành “${c.title}”`,
  LESSON_MOVED: (c) =>
    c.moduleTitle
      ? `Chuyển bài “${c.title}” từ chương “${c.previousModuleTitle}” sang “${c.moduleTitle}”`
      : `Đổi vị trí bài “${c.title}”`,
  LESSON_CONTENT: (c) => `Sửa nội dung bài “${c.title}”`,
  LESSON_SETTINGS: (c) => `Sửa cài đặt bài “${c.title}”: ${fieldNames(c)}`,
}

/** The notification of a request says the same (backend modules/courses/change_texts.py). */
export const changeText = (change: PublishChange): string => TEXTS[change.kind](change)
