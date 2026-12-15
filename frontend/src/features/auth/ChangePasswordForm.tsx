import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { CircleAlert } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { z } from 'zod'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ApiError, PASSWORD_RULE_MESSAGES, errorMessage } from '@/lib/problem'

import { changePassword } from './api'
import { FormField } from './FormField'

const schema = z
  .object({
    currentPassword: z.string().min(1, 'Nhập mật khẩu hiện tại.').max(128),
    newPassword: z
      .string()
      .min(12, PASSWORD_RULE_MESSAGES.TOO_SHORT)
      .max(128, PASSWORD_RULE_MESSAGES.TOO_LONG),
    confirmPassword: z.string(),
  })
  .refine((v) => v.newPassword === v.confirmPassword, {
    path: ['confirmPassword'],
    message: 'Mật khẩu nhập lại không khớp.',
  })

type Values = z.infer<typeof schema>

type ChangePasswordFormProps = {
  onSuccess: () => Promise<void> | void
  onCancel?: () => void
  cancelLabel?: string
}

/**
 * Figma "Hộp thoại · Đổi mật khẩu" (363:20618). Password rule hint follows the
 * decision of 14/12/2026 (12+ characters, no forced character classes), not the
 * 8-character hint in Figma.
 */
export function ChangePasswordForm({ onSuccess, onCancel, cancelLabel = 'Hủy' }: ChangePasswordFormProps) {
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { currentPassword: '', newPassword: '', confirmPassword: '' },
  })
  const mutation = useMutation({
    mutationFn: (values: Values) =>
      changePassword({
        currentPassword: values.currentPassword,
        newPassword: values.newPassword,
      }),
    onSuccess: () => onSuccess(),
    onError: (error) => {
      if (!(error instanceof ApiError)) return
      if (error.code === 'WRONG_CURRENT_PASSWORD') {
        form.setError('currentPassword', { message: errorMessage(error) })
      } else if (error.code === 'WEAK_PASSWORD') {
        const reasons = error
          .fieldErrors('newPassword')
          .map((e) => PASSWORD_RULE_MESSAGES[e.code] ?? e.message)
          .filter(Boolean)
        form.setError('newPassword', { message: reasons.join(' ') || errorMessage(error) })
      }
    },
  })
  const { errors } = form.formState
  const fieldErrorShown =
    mutation.error instanceof ApiError &&
    ['WRONG_CURRENT_PASSWORD', 'WEAK_PASSWORD'].includes(mutation.error.code)

  return (
    <form
      noValidate
      onSubmit={form.handleSubmit((values) => mutation.mutate(values))}
      className="flex flex-col gap-4"
    >
      {mutation.isError && !fieldErrorShown ? (
        <Alert variant="warning">
          <CircleAlert />
          <AlertDescription className="text-[13px] leading-5">
            {errorMessage(mutation.error)}
          </AlertDescription>
        </Alert>
      ) : null}

      <FormField id="currentPassword" label="Mật khẩu hiện tại" error={errors.currentPassword?.message}>
        <Input
          id="currentPassword"
          type="password"
          autoComplete="current-password"
          autoFocus
          aria-invalid={!!errors.currentPassword}
          {...form.register('currentPassword')}
        />
      </FormField>

      <FormField
        id="newPassword"
        label="Mật khẩu mới"
        error={errors.newPassword?.message}
        hint="Tối thiểu 12 ký tự. Nên dùng một cụm từ dễ nhớ; tránh mật khẩu phổ biến hoặc chứa email."
      >
        <Input
          id="newPassword"
          type="password"
          autoComplete="new-password"
          aria-invalid={!!errors.newPassword}
          {...form.register('newPassword')}
        />
      </FormField>

      <FormField id="confirmPassword" label="Nhập lại mật khẩu mới" error={errors.confirmPassword?.message}>
        <Input
          id="confirmPassword"
          type="password"
          autoComplete="new-password"
          aria-invalid={!!errors.confirmPassword}
          {...form.register('confirmPassword')}
        />
      </FormField>

      <p className="rounded-lg bg-muted px-3 py-2.5 text-[13px] leading-5 text-text-secondary">
        Sau khi đổi, bạn sẽ bị đăng xuất khỏi mọi thiết bị khác.
      </p>

      <div className="flex justify-end gap-2">
        {onCancel ? (
          <Button type="button" variant="outline" size="s" onClick={onCancel}>
            {cancelLabel}
          </Button>
        ) : null}
        <Button type="submit" size="s" disabled={mutation.isPending}>
          {mutation.isPending ? 'Đang đổi…' : 'Đổi mật khẩu'}
        </Button>
      </div>
    </form>
  )
}
