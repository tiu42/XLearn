import { Award, BellRing, BookOpen, CalendarClock, Megaphone, type LucideIcon } from 'lucide-react'

type Kind = { label: string; icon: LucideIcon; action: string }

const KINDS: Record<string, Kind> = {
  COURSE_ASSIGNED: { label: 'Khóa học được chỉ định', icon: BookOpen, action: 'Xem khóa học' },
  COURSE_DUE_SOON: { label: 'Nhắc hạn hoàn thành', icon: CalendarClock, action: 'Vào học ngay' },
  COURSE_MESSAGE: { label: 'Thông báo khóa học', icon: Megaphone, action: 'Xem khóa học' },
  CERTIFICATE_ISSUED: { label: 'Chứng chỉ', icon: Award, action: 'Xem chứng chỉ' },
}

const OTHER: Kind = { label: 'Thông báo', icon: BellRing, action: 'Xem chi tiết' }

/** Types the web does not know yet still show, with a plain bell. */
export function kindOf(type: string): Kind {
  return KINDS[type] ?? OTHER
}

const WEEKDAYS = ['Chủ Nhật', 'Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy']

function startOfDay(date: Date): number {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime()
}

/** Figma's list: "Hôm nay, 08:15", "Hôm qua, 14:02", "Thứ Năm" this week, else "20/11". */
export function shortTime(iso: string, now = new Date()): string {
  const at = new Date(iso)
  const days = Math.round((startOfDay(now) - startOfDay(at)) / 86_400_000)
  const hm = at.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })
  if (days <= 0) return `Hôm nay, ${hm}`
  if (days === 1) return `Hôm qua, ${hm}`
  if (days < 7) return WEEKDAYS[at.getDay()]
  const dm = `${String(at.getDate()).padStart(2, '0')}/${String(at.getMonth() + 1).padStart(2, '0')}`
  return at.getFullYear() === now.getFullYear() ? dm : `${dm}/${at.getFullYear()}`
}

/** The detail pane: full date and time. */
export function fullTime(iso: string): string {
  return new Date(iso).toLocaleString('vi-VN', {
    hour: '2-digit',
    minute: '2-digit',
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  })
}
