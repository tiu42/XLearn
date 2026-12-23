import { formatDay, vnDay } from '@/components/app/course/format'

const VN_TIME = new Intl.DateTimeFormat('vi-VN', {
  timeZone: 'Asia/Ho_Chi_Minh',
  hour: '2-digit',
  minute: '2-digit',
})

/** "Hôm nay 08:12", "03/11/2026 09:00" (Figma 353:19471). */
export function loginLabel(timestamp: string | null): string {
  if (!timestamp) return 'Chưa đăng nhập'
  const day = vnDay(timestamp)
  const time = VN_TIME.format(new Date(timestamp))
  return day === vnDay(new Date()) ? `Hôm nay ${time}` : `${formatDay(day, true)} ${time}`
}

/** A strong random password for the admin to hand over: 16 letters and digits, no look-alikes. */
export function randomPassword(): string {
  const alphabet = 'abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789'
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  const chars = [...bytes].map((b) => alphabet[b % alphabet.length])
  return [0, 4, 8, 12].map((i) => chars.slice(i, i + 4).join('')).join('-')
}
