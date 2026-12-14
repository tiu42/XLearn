import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { CircleAlert } from 'lucide-react'
import { Controller, useForm } from 'react-hook-form'
import { z } from 'zod'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { errorMessage } from '@/lib/problem'

import { login } from './api'
import { ForgotPasswordPopover } from './ForgotPasswordPopover'
import { FormField } from './FormField'

const schema = z.object({
  email: z.string().trim().min(1, 'Nhập email công ty.').email('Email không hợp lệ.').max(200),
  password: z.string().min(1, 'Nhập mật khẩu.').max(128),
  rememberMe: z.boolean(),
})

type Values = z.infer<typeof schema>

type LoginFormProps = {
  /** Called after a successful login, with the mustChangePassword flag. */
  onSuccess: (mustChangePassword: boolean) => Promise<void> | void
}

/** Figma "Login Form" (318:15176) and its error states (363:20307, 363:20365, 363:20423). */
export function LoginForm({ onSuccess }: LoginFormProps) {
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { email: '', password: '', rememberMe: false },
  })
  const mutation = useMutation({
    mutationFn: login,
    onSuccess: (data) => onSuccess(data.mustChangePassword),
    onError: () => form.resetField('password'),
  })
  const { errors } = form.formState

  return (
    <form
      noValidate
      onSubmit={form.handleSubmit((values) => mutation.mutate(values))}
      className="flex flex-col gap-5"
    >
      <div className="flex flex-col gap-2">
        <h1 className="text-[28px] leading-9 font-semibold tracking-[-0.56px]">Đăng nhập</h1>
        <p className="text-sm leading-[21px] text-text-secondary">
          Chào mừng bạn quay lại! Nhập thông tin tài khoản công ty.
        </p>
      </div>

      {mutation.isError ? (
        <Alert variant="warning">
          <CircleAlert />
          <AlertDescription className="text-[13px] leading-5">
            {errorMessage(mutation.error)}
          </AlertDescription>
        </Alert>
      ) : null}

      <FormField id="email" label="Email công ty" error={errors.email?.message}>
        <Input
          id="email"
          type="email"
          autoComplete="username"
          autoFocus
          placeholder="ten.ban@congty.vn"
          aria-invalid={!!errors.email}
          aria-describedby={errors.email ? 'email-error' : undefined}
          {...form.register('email')}
        />
      </FormField>

      <FormField id="password" label="Mật khẩu" error={errors.password?.message}>
        <Input
          id="password"
          type="password"
          autoComplete="current-password"
          aria-invalid={!!errors.password}
          aria-describedby={errors.password ? 'password-error' : undefined}
          {...form.register('password')}
        />
      </FormField>

      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Controller
            control={form.control}
            name="rememberMe"
            render={({ field }) => (
              <Checkbox
                id="rememberMe"
                checked={field.value}
                onCheckedChange={(checked) => field.onChange(checked === true)}
                className="size-[18px]"
              />
            )}
          />
          <Label htmlFor="rememberMe" className="text-sm leading-[21px] font-normal">
            Ghi nhớ đăng nhập
          </Label>
        </div>
        <ForgotPasswordPopover />
      </div>

      <Button type="submit" size="m" className="w-full" disabled={mutation.isPending}>
        {mutation.isPending ? 'Đang đăng nhập…' : 'Đăng nhập'}
      </Button>

      <p className="text-center text-[13px] leading-5 text-muted-foreground">
        Chưa có tài khoản? Tài khoản do quản trị viên tạo – vui lòng liên hệ quản trị viên.
      </p>
    </form>
  )
}
