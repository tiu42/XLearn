import { formatDay, vnDay } from '@/components/app/course/format'

import type { MyExamRow } from './api'

const VN_TIME = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'Asia/Ho_Chi_Minh',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
})

/** "09:00", Vietnam time. */
export function formatTime(timestamp: string): string {
  return VN_TIME.format(new Date(timestamp))
}

/**
 * When it takes place, as in Figma 318:18547: "Mở 05/12 · 09:00 – 09:45" (or without the end
 * when it closes another day), "Đóng 20/12 · 17:00", "Đã đóng 20/12". Opening and closing by
 * hand leave openAt / closeAt empty until then.
 */
export function scheduleLabel(exam: Pick<MyExamRow, 'state' | 'openAt' | 'closeAt'>): string {
  const { state, openAt, closeAt } = exam
  if (state === 'ENDED') return closeAt ? `Đã đóng ${formatDay(vnDay(closeAt))}` : 'Đã đóng'
  if (state === 'ONGOING') {
    return closeAt ? `Đóng ${formatDay(vnDay(closeAt))} · ${formatTime(closeAt)}` : 'Đang mở'
  }
  if (!openAt) return 'Chưa có lịch thi'
  const opens = `Mở ${formatDay(vnDay(openAt))} · ${formatTime(openAt)}`
  return closeAt && vnDay(closeAt) === vnDay(openAt) ? `${opens} – ${formatTime(closeAt)}` : opens
}
