import { Pill } from '@/components/app/course/Pill'

import type { AdminCertificateState } from './api'

const LABEL: Record<AdminCertificateState, string> = {
  ACTIVE: 'Còn hiệu lực',
  EXPIRING: 'Sắp hết hạn',
  EXPIRED: 'Đã hết hạn',
  REVOKED: 'Đã thu hồi',
}

const TONE = {
  ACTIVE: 'success',
  EXPIRING: 'warning',
  EXPIRED: 'neutral',
  REVOKED: 'danger',
} as const

export function CertificateStatePill({ state }: { state: AdminCertificateState }) {
  return <Pill tone={TONE[state]}>{LABEL[state]}</Pill>
}
