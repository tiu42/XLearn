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

/** "Hiệu lực đến" of the info card: "12/10/2027 · còn 317 ngày", "Không thời hạn". */
export function expiryValue(cert: Pick<MyCertificateRow, 'state' | 'expiresAt'>): string {
  if (!cert.expiresAt) return 'Không thời hạn'
  const day = vnDay(cert.expiresAt)
  const date = formatDay(day, true)
  if (cert.state === 'EXPIRED') return `${date} · đã hết hạn`
  const days = daysUntil(day)
  return days > 0 ? `${date} · còn ${days} ngày` : `${date} · hết hạn hôm nay`
}

/** dd/mm/yyyy in Vietnam. */
export function formatDate(timestamp: string): string {
  return formatDay(vnDay(timestamp), true)
}

/** ABCDEFGHJKLMNPQR → ABCD-EFGH-JKLM-NPQR, as printed on the certificate. */
export function groupCode(code: string): string {
  return code.match(/.{1,4}/g)?.join('-') ?? code
}

export const CODE_LENGTH = 16

/** What was typed or pasted, as the API wants it: dashes and spaces dropped, upper case. */
export function normalizeCode(input: string): string {
  return input.toUpperCase().replace(/[^A-Z0-9]/g, '')
}

/** The verification page of ``code``, as a full link to share (UC-14 3a). */
export function verifyLink(code: string): string {
  return `${window.location.origin}/certificates/verify?code=${groupCode(code)}`
}
