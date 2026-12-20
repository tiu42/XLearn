import { formatDay, vnDay } from '@/components/app/course/format'

import type { CertificateState, MyCertificateRow } from './api'

export const STATE_LABEL: Record<CertificateState, string> = {
  ACTIVE: 'Còn hiệu lực',
  EXPIRING: 'Sắp hết hạn',
  EXPIRED: 'Đã hết hạn',
}

const DAY_MS = 86_400_000

/** Calendar days in Vietnam from today to ``day`` (YYYY-MM-DD). */
function daysUntil(day: string): number {
  return Math.round((Date.parse(day) - Date.parse(vnDay(new Date()))) / DAY_MS)
}

/**
 * The line under the title, as in Figma 318:18836: "Không thời hạn", "Hiệu lực đến 12/10/2027",
 * "Hết hạn sau 18 ngày · 16/12/2026", "Hết hạn từ 03/09/2026".
 */
export function validityLabel(cert: Pick<MyCertificateRow, 'state' | 'expiresAt'>): string {
  if (!cert.expiresAt) return 'Không thời hạn'
  const day = vnDay(cert.expiresAt)
  const date = formatDay(day, true)
  if (cert.state === 'EXPIRED') return `Hết hạn từ ${date}`
  if (cert.state === 'ACTIVE') return `Hiệu lực đến ${date}`
  const days = daysUntil(day)
  return days > 0 ? `Hết hạn sau ${days} ngày · ${date}` : `Hết hạn hôm nay · ${date}`
}
