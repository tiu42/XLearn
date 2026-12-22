import { useId, useState, type FormEvent, type ReactNode } from 'react'
import { RefreshCw } from 'lucide-react'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogBody,
  DialogClose,
  DialogContent,
  DialogFooter,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { FormField } from '@/features/auth/FormField'
import { ApiError, errorMessage, PASSWORD_RULE_MESSAGES } from '@/lib/problem'

import { useDisableUser, useResetPassword, type AdminUser } from './api'
import { randomPassword } from './format'

function SmallForm({
  title,
  user,
  error,
  busy,
  submitLabel,
  destructive,
  onSubmit,
  onClose,
  children,
}: {
  title: string
  user: AdminUser
  error: string | null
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
              <span className="block font-semibold">{user.fullName}</span>
              <span className="text-muted-foreground">{user.email}</span>
            </p>
            {children}
            {error ? (
              <p role="alert" className="text-[13px] leading-5 text-primary-700">
                {error}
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

/** Figma 353:21012 Cấp lại mật khẩu (UC-22 3c). */
export function ResetPasswordDialog({
  user,
  onClose,
  onDone,
}: {
  user: AdminUser
  onClose: () => void
  onDone: (password: string) => void
}) {
  const id = useId()
  const reset = useResetPassword(user.id)
  const [password, setPassword] = useState(randomPassword)
  const ruleError =
    reset.error instanceof ApiError
      ? reset.error.fieldErrors('password').map((e) => PASSWORD_RULE_MESSAGES[e.code] ?? e.message)[0]
      : undefined
  const tooShort = password.length > 0 && password.length < 12
  return (
    <SmallForm
      title="Cấp lại mật khẩu"
      user={user}
      error={reset.error && !ruleError ? errorMessage(reset.error) : null}
      busy={reset.isPending}
      submitLabel="Cấp lại mật khẩu"
      onSubmit={() => !tooShort && reset.mutate(password, { onSuccess: () => onDone(password) })}
      onClose={onClose}
    >
      <FormField
        id={id}
        label="Mật khẩu mới"
        error={tooShort ? PASSWORD_RULE_MESSAGES.TOO_SHORT : ruleError}
        hint="Người dùng bị đăng xuất khỏi mọi thiết bị và phải đổi mật khẩu ở lần đăng nhập kế tiếp."
      >
        <div className="flex gap-2">
          <Input
            id={id}
            value={password}
            maxLength={128}
            spellCheck={false}
            autoComplete="new-password"
            className="font-mono"
            onChange={(e) => setPassword(e.target.value)}
          />
          <Button
            type="button"
            variant="outline"
            size="m"
            className="border-input bg-surface"
            aria-label="Tạo mật khẩu ngẫu nhiên"
            onClick={() => setPassword(randomPassword())}
          >
            <RefreshCw aria-hidden />
          </Button>
        </div>
      </FormField>
    </SmallForm>
  )
}

const MAX_REASON = 300

/** Figma 353:21116 Vô hiệu hóa tài khoản (UC-22 3a). */
export function DisableDialog({ user, onClose }: { user: AdminUser; onClose: () => void }) {
  const id = useId()
  const disable = useDisableUser(user.id)
  const [reason, setReason] = useState('')
  const [tried, setTried] = useState(false)
  const missing = tried && !reason.trim()
  return (
    <SmallForm
      title="Vô hiệu hóa tài khoản"
      user={user}
      error={disable.error ? errorMessage(disable.error) : null}
      busy={disable.isPending}
      submitLabel="Vô hiệu hóa"
      destructive
      onSubmit={() => {
        setTried(true)
        if (reason.trim()) disable.mutate(reason.trim(), { onSuccess: onClose })
      }}
      onClose={onClose}
    >
      <p className="text-[13px] leading-5 text-muted-foreground">
        Người dùng bị đăng xuất khỏi mọi thiết bị và không đăng nhập được nữa. Lịch sử học, kết quả
        thi và chứng chỉ được giữ lại cho báo cáo; có thể kích hoạt lại bất cứ lúc nào.
      </p>
      <FormField
        id={id}
        label="Lý do"
        error={missing ? 'Nhập lý do, ví dụ “Nghỉ việc”.' : undefined}
        hint={`${reason.length}/${MAX_REASON}`}
      >
        <Textarea
          id={id}
          value={reason}
          maxLength={MAX_REASON}
          rows={3}
          aria-invalid={missing}
          onChange={(e) => setReason(e.target.value)}
        />
      </FormField>
    </SmallForm>
  )
}
