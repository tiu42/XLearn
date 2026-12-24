import { useQueryClient } from '@tanstack/react-query'
import { createFileRoute, redirect, useRouter } from '@tanstack/react-router'

import { AuthLayout } from '@/features/auth/AuthLayout'
import { homePathFor, meQuery } from '@/features/auth/api'
import { LoginForm } from '@/features/auth/LoginForm'

type LoginSearch = { redirect?: string }

/** Only same-site paths, never "//evil.com" or absolute URLs. */
function safeRedirect(value: unknown): string | undefined {
  return typeof value === 'string' && value.startsWith('/') && !value.startsWith('//')
    ? value
    : undefined
}

// SCR-P01 Đăng nhập (UC-01), Figma 318:15152.
export const Route = createFileRoute('/login')({
  validateSearch: (search: Record<string, unknown>): LoginSearch => ({
    redirect: safeRedirect(search.redirect),
  }),
  beforeLoad: ({ context }) => {
    if (context.me) throw redirect({ to: homePathFor(context.me) })
  },
  component: LoginPage,
})

function LoginPage() {
  const router = useRouter()
  const queryClient = useQueryClient()
  const search = Route.useSearch()

  async function afterLogin(mustChangePassword: boolean) {
    queryClient.removeQueries({ queryKey: meQuery.queryKey })
    const me = await queryClient.fetchQuery(meQuery)
    await router.invalidate()
    if (mustChangePassword) {
      await router.navigate({ to: '/change-password' })
    } else {
      // "/" only means the app was opened: go to the space of the highest role.
      const back = search.redirect === '/' ? undefined : search.redirect
      await router.navigate({ to: back ?? homePathFor(me) })
    }
  }

  return (
    <AuthLayout>
      <LoginForm onSuccess={afterLogin} />
    </AuthLayout>
  )
}
