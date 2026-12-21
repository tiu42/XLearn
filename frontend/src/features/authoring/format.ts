import { formatDay, vnDay } from '@/components/app/course/format'
import type { Category } from '@/features/catalog/api'

import type { CourseStatus } from './api'

export const STATUS_LABEL: Record<CourseStatus, string> = {
  PUBLISHED: 'Đã xuất bản',
  DRAFT: 'Bản nháp',
  ARCHIVED: 'Lưu trữ',
}

/** What the page being previewed is to learners now. */
export const PREVIEW_NOTICE: Record<CourseStatus, string> = {
  DRAFT: 'Khóa là bản nháp, người học chưa thấy trang này.',
  PUBLISHED: 'Đây là trang người học thấy trước khi tham gia.',
  ARCHIVED: 'Khóa đang lưu trữ, không còn hiện trong danh mục.',
}

export const STATUS_TONE = {
  PUBLISHED: 'success',
  DRAFT: 'warning',
  ARCHIVED: 'neutral',
} as const

const VN_TIME = new Intl.DateTimeFormat('vi-VN', {
  timeZone: 'Asia/Ho_Chi_Minh',
  hour: '2-digit',
  minute: '2-digit',
})

/** "14:05" today, else "18/12". */
export function updatedLabel(timestamp: string): string {
  const day = vnDay(timestamp)
  return day === vnDay(new Date()) ? VN_TIME.format(new Date(timestamp)) : formatDay(day)
}

/** 100 only when everyone is done. */
export function pctLabel(pct: number): string {
  return `${pct >= 100 ? 100 : Math.min(99, Math.round(pct))}%`
}

/** Each top category followed by its children, as options of one list. */
export function categoryOptions(categories: Category[]): { value: string; label: string }[] {
  const byOrder = [...categories].sort((a, b) => a.sortOrder - b.sortOrder)
  return byOrder
    .filter((c) => !c.parentId)
    .flatMap((parent) => [
      { value: parent.id, label: parent.name },
      ...byOrder
        .filter((c) => c.parentId === parent.id)
        .map((c) => ({ value: c.id, label: `– ${c.name}` })),
    ])
}
