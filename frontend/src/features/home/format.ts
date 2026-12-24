import { formatDay, vnDay } from '@/components/app/course/format'

import type { LearnerHome, TeachingHome } from './api'

const VN_HOUR = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'Asia/Ho_Chi_Minh',
  hour: 'numeric',
  hourCycle: 'h23',
})

/** "Nguyễn Minh Anh" → "Minh Anh", "Nguyễn Thị Hằng" → "Hằng", "Lê Hà" → "Hà". */
export function callName(fullName: string): string {
  const parts = fullName.trim().split(/\s+/)
  const middle = parts[parts.length - 2]
  const both = parts.length > 2 && middle !== 'Thị' && middle !== 'Văn'
  return parts.slice(both ? -2 : -1).join(' ')
}

export function greeting(fullName: string, now = new Date()): string {
  const hour = Number(VN_HOUR.format(now))
  const part = hour < 11 ? 'sáng' : hour < 14 ? 'trưa' : hour < 18 ? 'chiều' : 'tối'
  return `Chào buổi ${part}, ${callName(fullName)}`
}

/** The line under the greeting: the most pressing thing first. */
export function learnerSummary(home: LearnerHome): string {
  const { overdue, dueSoon } = home
  if (overdue && dueSoon) {
    return `Bạn có ${overdue} khóa đã quá hạn và ${dueSoon} khóa đến hạn trong 7 ngày tới.`
  }
  if (overdue) return `Bạn có ${overdue} khóa đã quá hạn.`
  if (dueSoon) return `Bạn có ${dueSoon} khóa đến hạn trong 7 ngày tới.`
  if (home.resume) return 'Không có khóa nào sắp đến hạn. Học tiếp khi bạn sẵn sàng.'
  return 'Bạn không còn khóa nào phải học.'
}

/** An admin has every course here, theirs or not. */
export function teachingSummary({ published, drafts }: TeachingHome, admin: boolean): string {
  if (published + drafts === 0) {
    return admin ? 'Hệ thống chưa có khóa học nào.' : 'Bạn chưa phụ trách khóa học nào.'
  }
  const parts = [
    ...(published ? [`${published} khóa đã xuất bản`] : []),
    ...(drafts ? [`${drafts} khóa đang là bản nháp`] : []),
  ]
  return `${admin ? 'Hệ thống có' : 'Bạn phụ trách'} ${parts.join(' và ')}.`
}

/** "2026-12-24" → "Hôm nay", "Ngày mai", else "26/12". */
export function nearDay(day: string, now = new Date()): string {
  const days = Math.round((Date.parse(day) - Date.parse(vnDay(now))) / 86_400_000)
  if (days === 0) return 'Hôm nay'
  if (days === 1) return 'Ngày mai'
  return formatDay(day)
}

/** The top of an axis for counts: the next 1, 2 or 5 × 10ⁿ, and even, so the middle is whole. */
export function axisTop(max: number): number {
  if (max <= 2) return 2
  const unit = 10 ** Math.floor(Math.log10(max))
  const top = [1, 2, 5, 10].map((n) => n * unit).find((n) => n >= max) ?? max
  return top % 2 ? top + 1 : top
}
