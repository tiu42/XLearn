import { useState, type FormEvent, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { Check, TriangleAlert } from 'lucide-react'

import { Breadcrumb } from '@/components/app/Breadcrumb'
import { PageHeader } from '@/components/app/PageHeader'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { ApiError } from '@/lib/problem'
import { cn } from '@/lib/utils'

import { verificationQuery, type CertificateVerification } from './api'
import { CODE_LENGTH, formatDate, groupCode, normalizeCode } from './format'

type CertificateVerifyPageProps = {
  /** From the URL: what was typed, or the link shared from a certificate. */
  code?: string
  onCheck: (code: string) => void
}

/**
 * Xác minh chứng chỉ (UC-14 3a), Figma 365:23223. For signed-in employees only (UC-14 3a,
 * 8.12), not public as Q-11 has it. The code is kept in the URL so the link can be shared.
 */
export function CertificateVerifyPage({ code, onCheck }: CertificateVerifyPageProps) {
  const [input, setInput] = useState(code ?? '')
  const [error, setError] = useState<string | null>(null)
  const normalized = code ? normalizeCode(code) : ''
  const checkable = normalized.length === CODE_LENGTH
  const query = useQuery({ ...verificationQuery(normalized), enabled: checkable })

  function submit(event: FormEvent) {
    event.preventDefault()
    const value = normalizeCode(input)
    if (value.length !== CODE_LENGTH) {
      setError(`Mã xác minh gồm ${CODE_LENGTH} chữ cái và chữ số, ví dụ ABCD-EFGH-JKLM-NPQR.`)
      return
    }
    setError(null)
    setInput(groupCode(value))
    onCheck(groupCode(value))
  }

  let result: ReactNode = null
  if (code && !checkable && !error) {
    result = <NotFound code={code} />
  } else if (checkable && query.data) {
    result = <Found verification={query.data} />
  } else if (checkable && query.isError) {
    result =
      query.error instanceof ApiError && query.error.status === 404 ? (
        <NotFound code={groupCode(normalized)} />
      ) : (
        <ResultCard tone="warning" title="Không kiểm tra được mã">
          <p className="text-[13px] leading-5 text-text-secondary">
            Kiểm tra kết nối mạng rồi thử lại.
          </p>
          <Button
            size="s"
            variant="outline"
            className="self-start bg-surface"
            onClick={() => void query.refetch()}
          >
            Thử lại
          </Button>
        </ResultCard>
      )
  }

  return (
    <>
      <Breadcrumb parent={<Link to="/certificates">Chứng chỉ</Link>} current="Xác minh" />
      <PageHeader
        title="Xác minh chứng chỉ"
        description="Nhập mã in trên chứng chỉ để kiểm tra tính hợp lệ."
      />
      <form
        noValidate
        onSubmit={submit}
        className="mb-6 flex flex-col gap-1.5 rounded-2xl border bg-card p-5"
      >
        <Label htmlFor="verification-code" className="text-sm leading-[21px] font-semibold">
          Mã xác minh
        </Label>
        <div className="flex gap-3">
          <Input
            id="verification-code"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="ABCD-EFGH-JKLM-NPQR"
            autoComplete="off"
            spellCheck={false}
            maxLength={40}
            aria-invalid={!!error}
            aria-describedby={error ? 'verification-code-error' : undefined}
            className="uppercase placeholder:normal-case"
          />
          <Button type="submit" size="m" disabled={checkable && query.isLoading}>
            Kiểm tra
          </Button>
        </div>
        {error ? (
          <p id="verification-code-error" className="text-[13px] leading-5 text-destructive">
            {error}
          </p>
        ) : null}
      </form>
      <div aria-live="polite" className="max-w-[480px]">
        {result}
      </div>
    </>
  )
}

const TONES = {
  success: 'bg-success-subtle text-success',
  warning: 'bg-warning-subtle text-warning',
}

function ResultCard({
  tone,
  title,
  children,
}: {
  tone: keyof typeof TONES
  title: string
  children: ReactNode
}) {
  return (
    <section className={cn('flex flex-col gap-2 rounded-2xl p-4', TONES[tone])}>
      <h2 className="flex items-center gap-2 text-base leading-6 font-semibold">
        {tone === 'success' ? (
          <Check aria-hidden className="size-4" />
        ) : (
          <TriangleAlert aria-hidden className="size-4" />
        )}
        {title}
      </h2>
      {children}
    </section>
  )
}

function NotFound({ code }: { code: string }) {
  return (
    <ResultCard tone="warning" title="Không tìm thấy chứng chỉ">
      <p className="text-[13px] leading-5 text-text-secondary">
        Mã “{code}” không khớp chứng chỉ nào. Kiểm tra lại mã trên chứng chỉ.
      </p>
    </ResultCard>
  )
}

const RESULT = {
  VALID: { tone: 'success', title: 'Chứng chỉ hợp lệ' },
  EXPIRED: { tone: 'warning', title: 'Chứng chỉ đã hết hạn' },
  REVOKED: { tone: 'warning', title: 'Chứng chỉ đã bị thu hồi' },
} as const

/** The certificate the code belongs to; an expired or revoked one says so in its title. */
function Found({ verification: v }: { verification: CertificateVerification }) {
  const rows: [string, string][] = [
    ['Người nhận', v.holderName],
    [v.source === 'EXAM' ? 'Kỳ thi' : 'Khóa học', v.title],
    ['Ngày cấp', formatDate(v.issuedAt)],
    ['Hiệu lực đến', v.expiresAt ? formatDate(v.expiresAt) : 'Không thời hạn'],
  ]
  const { tone, title } = RESULT[v.result]
  return (
    <ResultCard tone={tone} title={title}>
      <dl className="flex flex-col gap-1">
        {rows.map(([label, value]) => (
          <div key={label} className="flex items-start gap-4 text-[13px] leading-5">
            <dt className="shrink-0 text-text-secondary">{label}</dt>
            <dd className="ml-auto text-right font-semibold text-foreground">{value}</dd>
          </div>
        ))}
      </dl>
    </ResultCard>
  )
}
