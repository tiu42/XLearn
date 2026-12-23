import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { Check, ChevronRight, Download, Shield, ShieldCheck, ShieldOff } from 'lucide-react'

import { BookIcon } from '@/components/app/BookIcon'
import { Breadcrumb } from '@/components/app/Breadcrumb'
import { Pill } from '@/components/app/course/Pill'
import { EmptyState } from '@/components/app/EmptyState'
import { SidebarIcon } from '@/components/app/SidebarIcon'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { CertificateActions } from '@/features/certificate-admin/CertificateActions'
import { formatPoints } from '@/features/exam/format'
import { ApiError } from '@/lib/problem'
import { cn } from '@/lib/utils'

import {
  certificateQuery,
  downloadCertificatePdf,
  type CertificateDetail,
  type CertificateState,
} from './api'
import { CertificatePaper } from './CertificatePaper'
import { expiryValue, formatDate, groupCode, STATE_LABEL, validityLabel, verifyLink } from './format'

const STATE_TONE = {
  ACTIVE: 'success',
  EXPIRING: 'warning',
  EXPIRED: 'neutral',
} as const satisfies Record<CertificateState, string>

/**
 * SCR-L21 Chi tiết chứng chỉ (UC-14), Figma 318:18893: preview, PDF, verification link.
 * "Kết quả liên quan" has one row, since a certificate comes from a course or an exam.
 */
export function CertificateDetailPage({ certificateId }: { certificateId: string }) {
  const query = useQuery(certificateQuery(certificateId))
  const cert = query.data

  if (!cert) {
    if (!query.isError) return <Skeleton />
    return query.error instanceof ApiError && query.error.status === 404 ? (
      <EmptyState
        icon={<Shield />}
        title="Không tìm thấy chứng chỉ"
        description="Chứng chỉ không tồn tại, đã bị thu hồi hoặc không phải của bạn."
        action={<BackToCertificates />}
      />
    ) : (
      <EmptyState
        icon={<Shield />}
        title="Không tải được chứng chỉ"
        description="Kiểm tra kết nối mạng rồi thử lại."
        action={
          <Button size="m" onClick={() => void query.refetch()}>
            Thử lại
          </Button>
        }
      />
    )
  }

  return (
    <>
      <Breadcrumb parent={<Link to="/certificates">Chứng chỉ</Link>} current={cert.title} />
      <header className="mb-6 flex flex-wrap items-center gap-4">
        <div className="flex min-w-0 flex-[1_1_420px] flex-col gap-1.5">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <h1 className="text-[28px] leading-9 font-semibold tracking-[-0.56px]">
              {cert.title}
            </h1>
            <Pill tone={STATE_TONE[cert.state]}>{STATE_LABEL[cert.state]}</Pill>
          </div>
          <p className="text-sm leading-[21px] text-text-secondary">
            Cấp ngày {formatDate(cert.issuedAt)} · {validityLabel(cert)}
          </p>
        </div>
        <Actions cert={cert} />
      </header>
      {cert.revoked ? (
        <Alert variant="warning" role="note" className="mb-6">
          <ShieldOff />
          <AlertDescription className="text-[13px] leading-5">
            Chứng chỉ đã bị thu hồi ngày {formatDate(cert.revoked.at)}
            {cert.revoked.reason ? ` · Lý do: ${cert.revoked.reason}` : ''}. Người nhận không còn
            thấy chứng chỉ này.
          </AlertDescription>
        </Alert>
      ) : null}
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
        <section
          aria-label="Xem trước chứng chỉ"
          className="flex flex-col items-center gap-4 rounded-2xl border bg-subtle p-4 sm:p-8"
        >
          <CertificatePaper cert={cert} />
          <p className="text-center text-[13px] leading-5 text-muted-foreground">
            Bản xem trước · tệp PDF tải về có mã QR để xác minh
          </p>
        </section>
        <div className="flex flex-col gap-4">
          <InfoCard cert={cert} />
          <RelatedCard cert={cert} />
          <VerifyCard cert={cert} />
        </div>
      </div>
    </>
  )
}

function BackToCertificates() {
  return (
    <Button asChild variant="outline" size="m" className="bg-surface">
      <Link to="/certificates">Về danh sách chứng chỉ</Link>
    </Button>
  )
}

/** Copies the link for 2 s, then shows the label again. */
function useCopied(): [boolean, (text: string) => Promise<void>] {
  const [copied, setCopied] = useState(false)
  const timer = useRef<number>(undefined)
  useEffect(() => () => window.clearTimeout(timer.current), [])
  async function copy(text: string) {
    await navigator.clipboard.writeText(text)
    setCopied(true)
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => setCopied(false), 2000)
  }
  return [copied, copy]
}

function Actions({ cert }: { cert: CertificateDetail }) {
  const [copied, copy] = useCopied()
  const [copyFailed, setCopyFailed] = useState(false)
  const download = useMutation({ mutationFn: () => downloadCertificatePdf(cert.id) })
  let note: string | null = null
  if (download.isError) note = 'Không tải được tệp PDF. Hãy thử lại.'
  else if (copyFailed) note = 'Không sao chép được. Hãy chép liên kết ở mục Xác thực trực tuyến.'

  return (
    <div className="flex flex-col items-start gap-1.5 sm:items-end">
      <div className="flex flex-wrap gap-3">
        <Button
          variant="outline"
          size="m"
          className="bg-surface"
          onClick={() => {
            setCopyFailed(false)
            copy(verifyLink(cert.verificationCode)).catch(() => setCopyFailed(true))
          }}
        >
          {copied ? (
            <>
              <Check aria-hidden />
              Đã sao chép liên kết
            </>
          ) : (
            'Sao chép liên kết xác thực'
          )}
        </Button>
        <Button size="m" disabled={download.isPending} onClick={() => download.mutate()}>
          {download.isPending ? 'Đang tạo PDF…' : 'Tải PDF'}
          <Download aria-hidden />
        </Button>
        {cert.canManage && !cert.revoked ? (
          <CertificateActions
            certificate={{
              id: cert.id,
              title: cert.title,
              holderName: cert.holderName,
              expiresAt: cert.expiresAt,
            }}
          />
        ) : null}
      </div>
      <p role="status" className="text-[13px] leading-5 text-primary-700 empty:hidden">
        {note}
      </p>
    </div>
  )
}

function Card({
  title,
  className,
  children,
}: {
  title: ReactNode
  className?: string
  children: ReactNode
}) {
  return (
    <section className={cn('flex flex-col rounded-2xl border bg-card p-5', className)}>
      <h2 className="flex items-center gap-2 text-base leading-6 font-semibold">{title}</h2>
      {children}
    </section>
  )
}

function InfoCard({ cert }: { cert: CertificateDetail }) {
  const rows: [string, string][] = [
    ['Mã chứng chỉ', groupCode(cert.verificationCode)],
    ['Điều kiện cấp', cert.exam ? 'Đạt kỳ thi' : 'Hoàn thành khóa học'],
    ['Ngày cấp', formatDate(cert.issuedAt)],
    ['Hiệu lực đến', expiryValue(cert)],
  ]
  return (
    <Card title="Thông tin chứng chỉ" className="gap-3">
      <dl className="flex flex-col gap-2.5">
        {rows.map(([label, value]) => (
          <div key={label} className="flex items-start gap-3 border-b pb-2.5 text-[13px] leading-5">
            <dt className="w-28 shrink-0 text-muted-foreground">{label}</dt>
            <dd className="min-w-0 flex-1 break-words">{value}</dd>
          </div>
        ))}
      </dl>
    </Card>
  )
}

const ROW_LINK =
  'flex items-center gap-3 rounded-lg outline-none hover:bg-subtle focus-visible:ring-3 focus-visible:ring-ring/50 -mx-2 px-2 py-1.5'

/** The course with its progress, or the exam with the passing attempt. */
function RelatedCard({ cert }: { cert: CertificateDetail }) {
  const { course, exam } = cert
  let row: ReactNode = null
  if (course) {
    const pct = course.progressPct
    row = (
      <Link to="/courses/$slug" params={{ slug: course.slug }} className={ROW_LINK}>
        <BookIcon className="size-[18px] shrink-0" />
        <div className="flex min-w-0 flex-[1_1_420px] flex-col gap-1.5">
          <p className="text-sm leading-[21px] font-semibold">Khóa học · {course.title}</p>
          {pct !== null ? (
            <div className="flex items-center gap-2">
              <div className="h-1.5 w-[120px] overflow-hidden rounded-full bg-subtle">
                <div
                  className={cn('h-full rounded-full', pct >= 100 ? 'bg-success' : 'bg-primary-600')}
                  style={{ width: `${Math.min(pct, 100)}%` }}
                />
              </div>
              <p className="text-[13px] leading-5 text-text-secondary">
                {pct >= 100 ? 'Hoàn thành 100%' : `Đã học ${Math.round(pct)}%`}
              </p>
            </div>
          ) : null}
        </div>
        <ChevronRight aria-hidden className="size-4 shrink-0 text-muted-foreground" />
      </Link>
    )
  } else if (exam) {
    const parts = [
      exam.score !== null && exam.maxScore !== null
        ? `${formatPoints(exam.score)}/${formatPoints(exam.maxScore)}`
        : null,
      'Đạt',
      exam.submittedAt ? `thi ngày ${formatDate(exam.submittedAt)}` : null,
    ].filter(Boolean)
    row = (
      <Link
        to="/exams/$examId/attempts/$attemptId/review"
        params={{ examId: exam.id, attemptId: exam.attemptId }}
        className={ROW_LINK}
      >
        <SidebarIcon name="exam" />
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <p className="text-sm leading-[21px] font-semibold">Kỳ thi · {exam.title}</p>
          <p className="text-[13px] leading-5 text-text-secondary">{parts.join(' · ')}</p>
        </div>
        <ChevronRight aria-hidden className="size-4 shrink-0 text-muted-foreground" />
      </Link>
    )
  }
  if (!row) return null
  return (
    <Card title="Kết quả liên quan" className="gap-2.5">
      {row}
    </Card>
  )
}

function VerifyCard({ cert }: { cert: CertificateDetail }) {
  const code = groupCode(cert.verificationCode)
  return (
    <Card
      title={
        <>
          <ShieldCheck aria-hidden className="size-[18px] text-success" />
          Xác thực trực tuyến
        </>
      }
      className="gap-2.5"
    >
      <p className="text-[13px] leading-5 text-text-secondary">
        Người trong công ty kiểm tra tính hợp lệ bằng mã xác minh tại mục{' '}
        <Link
          to="/certificates/verify"
          className="font-medium text-foreground underline-offset-2 hover:underline"
        >
          Xác minh chứng chỉ
        </Link>
        :
      </p>
      <Link
        to="/certificates/verify"
        search={{ code }}
        className="rounded-[10px] bg-subtle p-2.5 text-[13px] leading-5 break-all text-primary-700 outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        {verifyLink(cert.verificationCode).replace(/^https?:\/\//, '')}
      </Link>
    </Card>
  )
}

/** 5.10: nothing at all during the first 300 ms. */
function Skeleton() {
  return (
    <div
      role="status"
      aria-label="Đang tải chứng chỉ"
      className="flex animate-in flex-col gap-6 delay-300 fill-mode-both fade-in-0"
    >
      <div className="h-5 w-56 animate-pulse rounded bg-subtle" />
      <div className="h-16 w-2/3 animate-pulse rounded-lg bg-subtle" />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
        <div className="h-[420px] animate-pulse rounded-2xl border bg-subtle" />
        <div className="flex flex-col gap-4">
          <div className="h-56 animate-pulse rounded-2xl border bg-subtle" />
          <div className="h-28 animate-pulse rounded-2xl border bg-subtle" />
        </div>
      </div>
    </div>
  )
}
