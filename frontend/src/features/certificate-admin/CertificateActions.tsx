import { useId, useState, type FormEvent, type ReactNode } from 'react'
import { CalendarClock, Ellipsis, ShieldOff } from 'lucide-react'

import { formatDay, vnDay } from '@/components/app/course/format'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Dialog,
  DialogBody,
  DialogClose,
  DialogContent,
  DialogFooter,
} from '@/components/ui/dialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { FormField } from '@/features/auth/FormField'
import { errorMessage } from '@/lib/problem'

import { useRenewCertificate, useRevokeCertificate } from './api'

const ITEM = 'gap-2.5 px-2.5 py-2'
const MAX_REASON = 500

/** What the dialogs need to say which certificate they act on. */
export type ManagedCertificate = {
  id: string
  title: string
  holderName?: string
  expiresAt: string | null
}

/** "⋯" of a certificate: renew or revoke it (owner of the course or exam, admin). */
export function CertificateActions({ certificate }: { certificate: ManagedCertificate }) {
  const [open, setOpen] = useState<'renew' | 'revoke' | null>(null)
  const close = () => setOpen(null)
  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            size="icon-lg"
            aria-label={`Thao tác với chứng chỉ ${certificate.title}`}
          >
            <Ellipsis className="size-5" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-52">
          <DropdownMenuItem className={ITEM} onSelect={() => setOpen('renew')}>
            <CalendarClock />
            Gia hạn
          </DropdownMenuItem>
          <DropdownMenuItem
            variant="destructive"
            className={ITEM}
            onSelect={() => setOpen('revoke')}
          >
            <ShieldOff />
            Thu hồi
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      {open === 'renew' ? <RenewDialog certificate={certificate} onClose={close} /> : null}
      {open === 'revoke' ? <RevokeDialog certificate={certificate} onClose={close} /> : null}
    </>
  )
}

type DialogProps = { certificate: ManagedCertificate; onClose: () => void }

function SmallForm({
  title,
  certificate,
  error,
  busy,
  submitLabel,
  destructive,
  onSubmit,
  onClose,
  children,
}: {
  title: string
  certificate: ManagedCertificate
  error: Error | null
  busy: boolean
  submitLabel: string
  destructive?: boolean
  onSubmit: () => void
  onClose: () => void
  children: ReactNode
}) {
  return (
    <Dialog open onOpenChange={(open) => !open && !busy && onClose()}>
      <DialogContent title={title} className="w-[480px]">
        <form
          noValidate
          className="flex min-h-0 flex-col"
          onSubmit={(e: FormEvent) => {
            e.preventDefault()
            onSubmit()
          }}
        >
          <DialogBody>
            <p className="text-sm leading-[21px]">
              <span className="block font-semibold break-words">{certificate.title}</span>
              {certificate.holderName ? (
                <span className="text-muted-foreground">{certificate.holderName}</span>
              ) : null}
            </p>
            {children}
            {error ? (
              <p role="alert" className="text-[13px] leading-5 text-primary-700">
                {errorMessage(error)}
              </p>
            ) : null}
          </DialogBody>
          <DialogFooter>
            <DialogClose asChild>
              <Button
                type="button"
                variant="outline"
                size="m"
                className="border-input bg-surface"
                disabled={busy}
              >
                Hủy
              </Button>
            </DialogClose>
            <Button
              type="submit"
              size="m"
              variant={destructive ? 'destructive' : 'default'}
              disabled={busy}
            >
              {busy ? 'Đang lưu…' : submitLabel}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function RenewDialog({ certificate, onClose }: DialogProps) {
  const id = useId()
  const renew = useRenewCertificate()
  const today = vnDay(new Date())
  const lastDay = certificate.expiresAt ? vnDay(certificate.expiresAt) : ''
  const [day, setDay] = useState(lastDay >= today ? lastDay : '')
  const [forever, setForever] = useState(certificate.expiresAt === null)
  const [checked, setChecked] = useState(false)
  const problem =
    checked && !forever
      ? !day
        ? 'Chọn ngày hết hạn mới.'
        : day < today
          ? 'Ngày hết hạn phải từ hôm nay trở đi.'
          : undefined
      : undefined
  return (
    <SmallForm
      title="Gia hạn chứng chỉ"
      certificate={certificate}
      error={renew.error}
      busy={renew.isPending}
      submitLabel="Gia hạn"
      onSubmit={() => {
        setChecked(true)
        if (forever) renew.mutate({ id: certificate.id, expiresAt: null }, { onSuccess: onClose })
        else if (day && day >= today)
          renew.mutate({ id: certificate.id, expiresAt: day }, { onSuccess: onClose })
      }}
      onClose={onClose}
    >
      <FormField
        id={id}
        label="Còn hiệu lực đến hết ngày"
        error={problem}
        hint={
          certificate.expiresAt
            ? `Hiện tại: đến hết ${formatDay(lastDay, true)}. Mã và bản chứng chỉ giữ nguyên.`
            : 'Hiện tại: vô thời hạn.'
        }
      >
        <Input
          id={id}
          type="date"
          min={today}
          value={day}
          disabled={forever}
          aria-invalid={Boolean(problem)}
          aria-describedby={problem ? `${id}-error` : `${id}-hint`}
          onChange={(e) => setDay(e.target.value)}
        />
      </FormField>
      <div className="flex items-center gap-2">
        <Checkbox
          id={`${id}-forever`}
          checked={forever}
          onCheckedChange={(value) => setForever(value === true)}
        />
        <Label htmlFor={`${id}-forever`} className="text-sm font-normal">
          Vô thời hạn
        </Label>
      </div>
    </SmallForm>
  )
}

function RevokeDialog({ certificate, onClose }: DialogProps) {
  const id = useId()
  const revoke = useRevokeCertificate()
  const [reason, setReason] = useState('')
  const [checked, setChecked] = useState(false)
  const problem = checked && !reason.trim() ? 'Vui lòng nhập lý do thu hồi.' : undefined
  return (
    <SmallForm
      title="Thu hồi chứng chỉ?"
      certificate={certificate}
      error={revoke.error}
      busy={revoke.isPending}
      submitLabel="Thu hồi"
      destructive
      onSubmit={() => {
        setChecked(true)
        if (reason.trim())
          revoke.mutate({ id: certificate.id, reason: reason.trim() }, { onSuccess: onClose })
      }}
      onClose={onClose}
    >
      <p className="text-sm leading-[21px] text-text-secondary">
        Người nhận không còn thấy chứng chỉ này, trang xác minh báo đã thu hồi. Không hoàn tác
        được; người học có thể được cấp chứng chỉ mới khi đạt lại điều kiện.
      </p>
      <FormField id={id} label="Lý do" error={problem} hint={`${reason.length}/${MAX_REASON} ký tự.`}>
        <Textarea
          id={id}
          className="min-h-24"
          maxLength={MAX_REASON}
          value={reason}
          aria-invalid={Boolean(problem)}
          aria-describedby={problem ? `${id}-error` : `${id}-hint`}
          onChange={(e) => setReason(e.target.value)}
        />
      </FormField>
    </SmallForm>
  )
}
