import { Check } from 'lucide-react'

import logoIcon from '@/assets/brand/logo-icon.svg'
import { formatPoints } from '@/features/exam/format'
import { cn } from '@/lib/utils'

import type { CertificateDetail, CertificateLayout } from './api'
import { formatDate, groupCode } from './format'

/** What the paper prints; the admin's preview (SCR-A10) fills it with sample data. */
export type PaperData = Pick<
  CertificateDetail,
  'holderName' | 'title' | 'issuedAt' | 'expiresAt' | 'verificationCode' | 'state' | 'exam'
> & { layout: CertificateLayout }

/**
 * The certificate as printed on its PDF, Figma 318:18911. Trimmed (21/12/2026): no
 * department under the name; the right column holds the expiry date. The company-wide layout
 * (UC-22 step 6, Figma 355:20758) adds the logo, the company name and, in the middle of the
 * footer instead of the seal, the signer. An exam's certificate says "đã đạt kỳ thi" and its
 * score, a course's "đã hoàn thành khóa học".
 */
export function CertificatePaper({ cert }: { cert: PaperData }) {
  const { layout } = cert
  const signed = Boolean(layout.signerName || layout.signatureUrl)
  const expired = cert.state === 'EXPIRED'
  const exam = cert.exam
  const score =
    exam && exam.score !== null && exam.maxScore !== null
      ? `${formatPoints(exam.score)}/${formatPoints(exam.maxScore)}`
      : null
  return (
    <div className="w-full rounded-xl bg-surface p-3.5 shadow-[0_1px_2px_0_#1c1a171a]">
      <div className="flex flex-col items-center gap-3.5 rounded-lg border-2 border-brand-border px-6 pt-10 pb-8 text-center sm:px-12">
        {layout.logoUrl ? (
          <img src={layout.logoUrl} alt="" className="h-12 max-w-56 object-contain" />
        ) : (
          <img src={logoIcon} alt="" className="size-10" />
        )}
        {layout.companyName ? (
          <p className="text-xs leading-4 font-semibold tracking-[0.08em] text-primary-700 uppercase">
            {layout.companyName}
          </p>
        ) : null}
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
          {signed ? (
            <div className="flex min-w-0 shrink-0 flex-col items-center gap-0.5">
              {layout.signatureUrl ? (
                <img src={layout.signatureUrl} alt="" className="h-12 max-w-40 object-contain" />
              ) : null}
              <p className="text-sm leading-[21px] font-semibold">{layout.signerName}</p>
              <p className="text-[13px] leading-5 text-text-secondary">{layout.signerTitle}</p>
            </div>
          ) : (
            <div
              aria-hidden
              className={cn(
                'flex size-16 shrink-0 items-center justify-center rounded-full text-white',
                expired ? 'bg-muted-foreground' : 'bg-primary-600',
              )}
            >
              <Check className="size-7" strokeWidth={2.25} />
            </div>
          )}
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
