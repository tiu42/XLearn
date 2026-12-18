import type { GradingMethod } from './api'

const ZONE = 'Asia/Ho_Chi_Minh'

export const GRADING_LABEL: Record<GradingMethod, string> = {
  HIGHEST: 'Lượt cao nhất',
  AVERAGE: 'Trung bình các lượt',
  FIRST: 'Lượt đầu tiên',
  LAST: 'Lượt cuối cùng',
}

const SCORE = new Intl.NumberFormat('vi-VN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

/** 7 → "7,00" (Figma). */
export function formatScore(value: number): string {
  return SCORE.format(value)
}

const PARTS = new Intl.DateTimeFormat('vi-VN', {
  timeZone: ZONE,
  weekday: 'long',
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
})

function parts(timestamp: string): Record<string, string> {
  return Object.fromEntries(
    PARTS.formatToParts(new Date(timestamp)).map((part) => [part.type, part.value]),
  )
}

/** "Thứ Hai, 01/12/2026, 08:00", in Vietnam time. */
export function formatDateTime(timestamp: string, withWeekday = true): string {
  const p = parts(timestamp)
  const weekday = p.weekday.charAt(0).toUpperCase() + p.weekday.slice(1)
  const date = `${p.day}/${p.month}/${p.year}, ${p.hour}:${p.minute}`
  return withWeekday ? `${weekday}, ${date}` : date
}

/** "08:00, 01/12/2026" */
export function formatTimeDate(timestamp: string): string {
  const p = parts(timestamp)
  return `${p.hour}:${p.minute}, ${p.day}/${p.month}/${p.year}`
}

/** "09:41" */
export function formatClock(timestamp: string): string {
  const p = parts(timestamp)
  return `${p.hour}:${p.minute}`
}

/** Time spent on an attempt, "mm:ss": "14:05", "75:20" past an hour. */
export function formatSpent(startedAt: string, endedAt: string): string {
  const seconds = Math.max(0, Math.round((Date.parse(endedAt) - Date.parse(startedAt)) / 1000))
  const mm = String(Math.floor(seconds / 60)).padStart(2, '0')
  return `${mm}:${String(seconds % 60).padStart(2, '0')}`
}

/** Countdown: "14:32", "1:05:09". */
export function formatRemaining(ms: number): string {
  const total = Math.max(0, Math.ceil(ms / 1000))
  const h = Math.floor(total / 3600)
  const mm = String(Math.floor((total % 3600) / 60)).padStart(2, '0')
  const ss = String(total % 60).padStart(2, '0')
  return h ? `${h}:${mm}:${ss}` : `${mm}:${ss}`
}
