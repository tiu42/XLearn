import { useMutation } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'

import logoIcon from '@/assets/brand/logo-icon.svg'
import seal from '@/assets/certificate/seal.svg'
import sealExpired from '@/assets/certificate/seal-expired.svg'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

import { downloadCertificatePdf, type MyCertificateRow } from './api'
import { validityLabel } from './format'

/**
 * The certificate in miniature, as in Figma's "Certificate Card" (160:1675). The signer line
 * stays empty until the company-wide layout exists (UC-22 step 6).
 */
function Paper({ holder, title, expired }: { holder: string; title: string; expired: boolean }) {
  return (
    <div
      aria-hidden
      className={cn(
        'flex h-[92px] w-[156px] flex-col rounded-[6px] bg-white p-1.5 shadow-[0_4px_12px_0_#12121a1a]',
        expired && 'opacity-55',
      )}
    >
      <div className="flex min-h-0 flex-1 flex-col items-center justify-center gap-0.5 overflow-hidden rounded-[4px] border border-brand-border px-2 py-1.5">
        <img src={logoIcon} alt="" className="size-3" />
        <p className="text-[6px] font-semibold tracking-[0.12em] whitespace-nowrap text-primary-700">
          CHỨNG CHỈ HOÀN THÀNH
        </p>
        <p className="max-w-full truncate text-[10px] font-semibold">{holder}</p>
        <p className="h-3 w-full truncate text-center text-[7px] text-text-secondary">{title}</p>
        <div className="flex w-full items-center justify-between">
          <span className="h-px w-11 bg-border" />
          <img src={expired ? sealExpired : seal} alt="" className="size-3.5" />
        </div>
      </div>
    </div>
  )
}

/** "Tải PDF" of a card, kept for expired certificates too (UC-14 2a), unlike Figma. */
function DownloadButton({ certificateId }: { certificateId: string }) {
  const download = useMutation({ mutationFn: () => downloadCertificatePdf(certificateId) })
  let label = 'Tải PDF'
  if (download.isPending) label = 'Đang tạo…'
  else if (download.isError) label = 'Lỗi, thử lại'
  return (
    <Button
      variant="outline"
      size="s"
      className="relative bg-surface px-4"
      disabled={download.isPending}
      aria-live="polite"
      onClick={() => download.mutate()}
    >
      {label}
    </Button>
  )
}

/**
 * Figma "Certificate Card" (160:1675), without its status tag (the validity line and the grey
 * card of an expired one say it).
 */
function CertificateCard({ cert, holder }: { cert: MyCertificateRow; holder: string }) {
  const expired = cert.state === 'EXPIRED'
  return (
    <li className="relative flex flex-col overflow-hidden rounded-2xl border bg-card transition-shadow hover:shadow-md">
      <div
        className={cn(
          'flex h-[136px] items-center justify-center',
          expired ? 'bg-subtle' : 'bg-brand-subtle',
        )}
      >
        <Paper holder={holder} title={cert.title} expired={expired} />
      </div>
      <div className="flex min-h-[168px] flex-1 flex-col justify-between gap-4 p-4">
        <div className="flex flex-col gap-1">
          <h2 className="text-base leading-6 font-semibold">
            {/* Covers the card, so the whole card opens it with one link in the tab order. */}
            <Link
              to="/certificates/$certificateId"
              params={{ certificateId: cert.id }}
              className="outline-none after:absolute after:inset-0 after:rounded-2xl focus-visible:after:ring-3 focus-visible:after:ring-ring/50"
            >
              {cert.title}
            </Link>
          </h2>
          <p
            className={cn(
              'truncate text-[13px] leading-5',
              cert.state === 'EXPIRING' ? 'text-warning' : 'text-text-secondary',
            )}
          >
            {validityLabel(cert)}
          </p>
        </div>
        <div className="flex items-center justify-between gap-2">
          {/* Above the link that covers the card. The title already is that link for keyboards. */}
          <Button asChild variant="ghost" size="s" className="relative px-3 text-text-secondary">
            <Link
              to="/certificates/$certificateId"
              params={{ certificateId: cert.id }}
              tabIndex={-1}
              aria-hidden
            >
              Xem chi tiết
            </Link>
          </Button>
          <DownloadButton certificateId={cert.id} />
        </div>
      </div>
    </li>
  )
}

// At most 4 columns (Figma), as the course cards: 60px is the three gaps.
const GRID = 'grid grid-cols-[repeat(auto-fill,minmax(max(240px,calc((100%-60px)/4)),1fr))] gap-5'

export function CertificateItems({
  certificates,
  holder,
  stale,
}: {
  certificates: MyCertificateRow[]
  /** The learner's name, printed on every certificate. */
  holder: string
  stale?: boolean
}) {
  return (
    <ul aria-busy={stale} className={cn(GRID, stale && 'opacity-60 transition-opacity')}>
      {certificates.map((cert) => (
        <CertificateCard key={cert.id} cert={cert} holder={holder} />
      ))}
    </ul>
  )
}

/** 5.10: nothing at all during the first 300 ms. */
export function CertificateItemsSkeleton() {
  return (
    <div
      role="status"
      aria-label="Đang tải danh sách chứng chỉ"
      className={cn(GRID, 'animate-in delay-300 fill-mode-both fade-in-0')}
    >
      {Array.from({ length: 4 }, (_, i) => (
        <div key={i} className="h-[306px] animate-pulse rounded-2xl border bg-subtle" />
      ))}
    </div>
  )
}
