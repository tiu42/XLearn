import { useId, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { CircleCheck, ImageUp } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { SavedNotice } from '@/components/app/PageTabs'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { FormField } from '@/features/auth/FormField'
import { LeaveGuard } from '@/features/authoring/LeaveGuard'
import { SaveFailedToast } from '@/features/authoring/SaveFailedToast'
import { useSaveFailure } from '@/features/authoring/use-save-failure'
import { CertificatePaper, type PaperData } from '@/features/certificates/CertificatePaper'
import { errorMessage } from '@/lib/problem'

import {
  certificateSettingsQuery,
  uploadCertificateImage,
  useSaveCertificateSettings,
  type CertificateImage,
  type CertificateSettings,
} from './api'

const MAX_BYTES = 2 * 1024 * 1024
const TYPES = ['image/png', 'image/jpeg', 'image/webp']

/** SCR-A10 Mẫu chứng chỉ (UC-22 step 6), Figma 355:20758. */
export function CertificateLayoutPage() {
  const query = useQuery(certificateSettingsQuery)
  if (query.data) return <Editor key={query.data.id ?? 'none'} saved={query.data} />
  if (!query.isError) {
    return <p className="py-10 text-center text-sm text-muted-foreground">Đang tải…</p>
  }
  return (
    <EmptyState
      title="Không tải được mẫu chứng chỉ"
      description="Kiểm tra kết nối mạng rồi thử lại."
      action={
        <Button size="m" onClick={() => void query.refetch()}>
          Thử lại
        </Button>
      }
    />
  )
}

type Form = {
  companyName: string
  signerName: string
  signerTitle: string
  logo: CertificateImage | null
  signature: CertificateImage | null
}

const toForm = (s: CertificateSettings): Form => ({
  companyName: s.companyName ?? '',
  signerName: s.signerName ?? '',
  signerTitle: s.signerTitle ?? '',
  logo: s.logo,
  signature: s.signature,
})

const EMPTY: Form = { companyName: '', signerName: '', signerTitle: '', logo: null, signature: null }

function Editor({ saved }: { saved: CertificateSettings }) {
  const id = useId()
  const [form, setForm] = useState(() => toForm(saved))
  const [notice, setNotice] = useState<string | null>(null)
  const save = useSaveCertificateSettings()
  const { failure, clear, showError } = useSaveFailure()
  const isDirty = JSON.stringify(form) !== JSON.stringify(toForm(saved))
  const change = (patch: Partial<Form>) => {
    setNotice(null)
    setForm((now) => ({ ...now, ...patch }))
  }
  const submit = () => {
    clear()
    save.mutate(
      {
        companyName: form.companyName.trim() || null,
        signerName: form.signerName.trim() || null,
        signerTitle: form.signerTitle.trim() || null,
        logoImageId: form.logo?.id ?? null,
        signatureImageId: form.signature?.id ?? null,
      },
      {
        onSuccess: () => setNotice('Đã lưu mẫu.'),
        onError: (error) => showError(error),
      },
    )
  }

  const sample: PaperData = {
    holderName: 'Nguyễn Minh Anh',
    title: 'An toàn thông tin cơ bản 2026',
    // Sample dates, as in Figma 355:20758.
    issuedAt: '2026-12-12T03:00:00Z',
    expiresAt: '2028-12-12T03:00:00Z',
    verificationCode: 'XL2026F3K21QABCD',
    state: 'ACTIVE',
    exam: null,
    layout: {
      companyName: form.companyName.trim() || null,
      signerName: form.signerName.trim() || null,
      signerTitle: form.signerTitle.trim() || null,
      logoUrl: form.logo?.url ?? null,
      signatureUrl: form.signature?.url ?? null,
    },
  }

  return (
    <>
      <SaveFailedToast failure={failure} title="Chưa lưu được mẫu" onClose={clear} />
      <LeaveGuard isDirty={() => isDirty} of="mẫu chứng chỉ" />
      <div className="flex flex-wrap items-start justify-between gap-x-4">
        <PageHeader
          title="Mẫu chứng chỉ"
          description="Một mẫu chung cho mọi khóa học và kỳ thi có cấp chứng chỉ · thời hạn do người đào tạo đặt ở từng khóa"
        />
        <div className="flex flex-wrap items-start justify-end gap-x-4">
          <SavedNotice icon={<CircleCheck aria-hidden className="size-4" />}>{notice}</SavedNotice>
          <div className="mb-6 flex gap-3">
            <Button
              type="button"
              variant="outline"
              size="m"
              className="border-input bg-surface"
              onClick={() => change(EMPTY)}
              disabled={JSON.stringify(form) === JSON.stringify(EMPTY)}
            >
              Khôi phục mặc định
            </Button>
            <Button type="button" size="m" disabled={!isDirty || save.isPending} onClick={submit}>
              {save.isPending ? 'Đang lưu…' : 'Lưu mẫu'}
            </Button>
          </div>
        </div>
      </div>
      <div className="grid items-start gap-5 lg:grid-cols-[360px_1fr]">
        <section className="flex flex-col gap-4 rounded-2xl border bg-card p-5">
          <h2 className="text-base font-semibold">Thông tin trên chứng chỉ</h2>
          <ImageField
            label="Logo"
            hint="PNG, JPEG hoặc WebP nền trong suốt · tối đa 2 MB"
            value={form.logo}
            onChange={(logo) => change({ logo })}
          />
          <FormField id={`${id}-company`} label="Tên công ty">
            <Input
              id={`${id}-company`}
              value={form.companyName}
              maxLength={200}
              placeholder="Công ty Cổ phần Sản xuất XL"
              onChange={(e) => change({ companyName: e.target.value })}
            />
          </FormField>
          <FormField id={`${id}-signer`} label="Người ký">
            <Input
              id={`${id}-signer`}
              value={form.signerName}
              maxLength={200}
              onChange={(e) => change({ signerName: e.target.value })}
            />
          </FormField>
          <FormField id={`${id}-title`} label="Chức vụ người ký">
            <Input
              id={`${id}-title`}
              value={form.signerTitle}
              maxLength={200}
              onChange={(e) => change({ signerTitle: e.target.value })}
            />
          </FormField>
          <ImageField
            label="Ảnh chữ ký"
            hint="Ảnh chữ ký nền trong suốt · tối đa 2 MB"
            value={form.signature}
            onChange={(signature) => change({ signature })}
          />
          <p className="rounded-xl bg-muted px-4 py-3 text-[13px] leading-5 text-text-secondary">
            Chứng chỉ đã cấp giữ nguyên mẫu tại thời điểm cấp. Thay đổi chỉ áp dụng cho chứng chỉ
            cấp sau khi lưu.
          </p>
        </section>
        <section className="flex flex-col gap-4 rounded-2xl border bg-card p-5">
          <h2 className="text-base font-semibold">Xem trước</h2>
          <CertificatePaper cert={sample} />
        </section>
      </div>
    </>
  )
}

function ImageField({
  label,
  hint,
  value,
  onChange,
}: {
  label: string
  hint: string
  value: CertificateImage | null
  onChange: (value: CertificateImage | null) => void
}) {
  const input = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  async function pick(file: File) {
    setProblem(null)
    if (!TYPES.includes(file.type)) return setProblem('Chọn tệp PNG, JPEG hoặc WebP.')
    if (file.size > MAX_BYTES) return setProblem('Ảnh tối đa 2 MB.')
    setBusy(true)
    try {
      onChange(await uploadCertificateImage(file))
    } catch (error) {
      setProblem(errorMessage(error))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-sm font-semibold">{label}</span>
      <div className="flex items-center gap-3 rounded-xl border border-dashed px-4 py-3">
        {value ? (
          <img src={value.url} alt="" className="h-10 max-w-32 object-contain" />
        ) : (
          <ImageUp aria-hidden className="size-5 text-muted-foreground" />
        )}
        <span className="flex-1" />
        <input
          ref={input}
          type="file"
          accept={TYPES.join(',')}
          className="sr-only"
          tabIndex={-1}
          onChange={(e) => {
            const file = e.target.files?.[0]
            e.target.value = ''
            if (file) void pick(file)
          }}
        />
        <Button
          type="button"
          variant="outline"
          size="s"
          className="border-input bg-surface"
          disabled={busy}
          onClick={() => input.current?.click()}
        >
          {busy ? 'Đang tải…' : value ? 'Thay ảnh' : 'Chọn ảnh'}
        </Button>
        {value ? (
          <Button type="button" variant="ghost" size="s" onClick={() => onChange(null)}>
            Bỏ
          </Button>
        ) : null}
      </div>
      {problem ? (
        <p role="alert" className="text-[13px] text-destructive">
          {problem}
        </p>
      ) : (
        <p className="text-[13px] leading-5 text-muted-foreground">{hint}</p>
      )}
    </div>
  )
}
