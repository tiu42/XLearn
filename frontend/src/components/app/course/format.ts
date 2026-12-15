import type { components } from '@/lib/api-client/client'

export type CourseLevel = components['schemas']['CourseLevel']
export type EnrollmentType = components['schemas']['EnrollmentType']
export type DueState = components['schemas']['DueState']

export const LEVEL_LABEL: Record<CourseLevel, string> = {
  BASIC: 'Cơ bản',
  INTERMEDIATE: 'Trung cấp',
  ADVANCED: 'Nâng cao',
}

/** 90 → "1 giờ 30", 120 → "2 giờ", 45 → "45 phút" (as in Figma). */
export function formatDuration(minutes: number): string {
  if (minutes < 60) return `${minutes} phút`
  const rest = minutes % 60
  const hours = `${Math.floor(minutes / 60)} giờ`
  return rest ? `${hours} ${String(rest).padStart(2, '0')}` : hours
}

const VN_DATE = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Ho_Chi_Minh' })

/** Calendar day in Vietnam, YYYY-MM-DD, of a timestamp. */
export function vnDay(timestamp: string | Date): string {
  return VN_DATE.format(new Date(timestamp))
}

/** YYYY-MM-DD → "22/11", with the year when it is not this year (or when asked). */
export function formatDay(day: string, withYear = day.slice(0, 4) !== vnDay(new Date()).slice(0, 4)) {
  const [year, month, date] = day.split('-')
  return withYear ? `${date}/${month}/${year}` : `${date}/${month}`
}

/** "Trần Quốc Huy", "Trần Quốc Huy +2" */
export function formatInstructors(names: string[]): string | null {
  if (names.length === 0) return null
  return names.length > 1 ? `${names[0]} +${names.length - 1}` : names[0]
}

export function actionLabel(pct: number, completed: boolean): string {
  if (completed) return 'Xem lại'
  return pct > 0 ? 'Tiếp tục học' : 'Bắt đầu học'
}
