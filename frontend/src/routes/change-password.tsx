import { useQueryClient } from '@tanstack/react-query'
import { createFileRoute, redirect, useRouter } from '@tanstack/react-router'

import { AuthLayout } from '@/features/auth/AuthLayout'
import { homePathFor, logout, meQuery } from '@/features/auth/api'
import { ChangePasswordForm } from '@/features/auth/ChangePasswordForm'

// Forced password change at first login (UC-01 6a). Not in Figma as a page: it reuses
// the login layout and the fields of the "Đổi mật khẩu" dialog (363:20618).
export const Route = createFileRoute('/change-password')({
  beforeLoad: ({ context, location }) => {
    if (!context.me) throw redirect({ to: '/login', search: { redirect: location.href } })
    if (!context.me.mustChangePassword) throw redirect({ to: homePathFor(context.me) })
  },
  component: ChangePasswordPage,
})

function ChangePasswordPage() {
  const router = useRouter()
  const queryClient = useQueryClient()

  async function afterChange() {
    queryClient.removeQueries({ queryKey: meQuery.queryKey })
    const me = await queryClient.fetchQuery(meQuery)
    await router.invalidate()
    await router.navigate({ to: homePathFor(me) })
  }

  async function signOut() {
    await logout().catch(() => undefined)
    queryClient.clear()
    await router.invalidate()
    await router.navigate({ to: '/login' })
  }

  return (
    <AuthLayout>
      <div className="flex flex-col gap-5">
        <div className="flex flex-col gap-2">
          <h1 className="text-[28px] leading-9 font-semibold tracking-[-0.56px]">Đổi mật khẩu</h1>
          <p className="text-sm leading-[21px] text-text-secondary">
            Đây là lần đăng nhập đầu tiên với mật khẩu do quản trị viên cấp. Hãy đặt mật khẩu
            mới để tiếp tục.
          </p>
        </div>
        <ChangePasswordForm onSuccess={afterChange} onCancel={signOut} cancelLabel="Đăng xuất" />
      </div>
    </AuthLayout>
  )
}
