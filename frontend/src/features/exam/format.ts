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

/** "09:00 · 15/12/2026", Vietnam time (Figma 365:21787). */
export function formatTimeDay(timestamp: string): string {
  return `${formatTime(timestamp)} · ${formatDay(vnDay(timestamp), true)}`
}

const POINTS = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 })

/** 100 → "100", 58.5 → "58,5". */
export function formatPoints(value: number): string {
  return POINTS.format(value)
}

/** Time left, roughly: "4 ngày 6 giờ", "3 giờ 20 phút", "12 phút". */
export function formatTimeLeft(ms: number): string {
  const minutes = Math.max(1, Math.ceil(ms / 60_000))
  const days = Math.floor(minutes / 1440)
  const hours = Math.floor((minutes % 1440) / 60)
  if (days) return hours ? `${days} ngày ${hours} giờ` : `${days} ngày`
  const rest = minutes % 60
  if (hours) return rest ? `${hours} giờ ${rest} phút` : `${hours} giờ`
  return `${minutes} phút`
}

/** Minutes as "hh:mm:ss": 45 → "00:45:00", 90 → "01:30:00". */
export function formatHms(minutes: number): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${pad(Math.floor(minutes / 60))}:${pad(minutes % 60)}:00`
}
