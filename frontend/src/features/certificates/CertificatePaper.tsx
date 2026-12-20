import { Check } from 'lucide-react'

import logoIcon from '@/assets/brand/logo-icon.svg'
import { formatPoints } from '@/features/exam/format'
import { cn } from '@/lib/utils'

import type { CertificateDetail } from './api'
import { formatDate, groupCode } from './format'

/**
 * The certificate as printed on its PDF, Figma 318:18911. Trimmed (21/12/2026): no
 * department under the name, no "Đơn vị cấp" until the company-wide layout exists (UC-22
 * step 6); the right column holds the expiry date instead. An exam's certificate says
 * "đã đạt kỳ thi" and its score, a course's "đã hoàn thành khóa học".
 */
export function CertificatePaper({ cert }: { cert: CertificateDetail }) {
  const expired = cert.state === 'EXPIRED'
  const exam = cert.exam
  const score =
    exam && exam.score !== null && exam.maxScore !== null
      ? `${formatPoints(exam.score)}/${formatPoints(exam.maxScore)}`
      : null
  return (
    <div className="w-full rounded-xl bg-surface p-3.5 shadow-[0_1px_2px_0_#1c1a171a]">
      <div className="flex flex-col items-center gap-3.5 rounded-lg border-2 border-brand-border px-6 pt-10 pb-8 text-center sm:px-12">
        <img src={logoIcon} alt="" className="size-10" />
        <p className="text-xs leading-4 font-semibold tracking-[0.12em] text-primary-700 uppercase">
          Chứng chỉ hoàn thành
        </p>
        <p className="text-sm leading-[21px] text-text-secondary">Chứng nhận</p>
        <p className="text-[28px] leading-9 font-semibold tracking-[-0.02em] sm:text-4xl">
          {cert.holderName}
        </p>
        <p className="text-sm leading-[21px] text-text-secondary">
          {exam ? 'đã đạt kỳ thi' : 'đã hoàn thành khóa học'}
        </p>
        <p className="text-lg leading-[26px] font-semibold tracking-[-0.01em]">{cert.title}</p>
        {score ? (
          <p className="text-[13px] leading-5 text-text-secondary">với {score} điểm</p>
        ) : null}
        <div className="h-6" />
        <div className="flex w-full items-end gap-6">
          <div className="flex min-w-0 flex-1 flex-col gap-1 text-left">
            <p className="text-xs leading-4 font-medium text-muted-foreground">Ngày cấp</p>
            <p className="text-sm leading-[21px] font-semibold">{formatDate(cert.issuedAt)}</p>
            <p className="text-[13px] leading-5 text-text-secondary">
              Mã: {groupCode(cert.verificationCode)}
            </p>
          </div>
          <div
            aria-hidden
            className={cn(
              'flex size-16 shrink-0 items-center justify-center rounded-full text-white',
              expired ? 'bg-muted-foreground' : 'bg-primary-600',
            )}
          >
            <Check className="size-7" strokeWidth={2.25} />
          </div>
          <div className="flex min-w-0 flex-1 flex-col gap-1 text-right">
            <p className="text-xs leading-4 font-medium text-muted-foreground">Hiệu lực đến</p>
            <p className="text-sm leading-[21px] font-semibold">
              {cert.expiresAt ? formatDate(cert.expiresAt) : 'Không thời hạn'}
            </p>
            {/* Keeps both columns the same height. */}
            <p className="text-[13px] leading-5 text-text-secondary">
              {expired ? 'Đã hết hạn' : '\u00a0'}
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}
