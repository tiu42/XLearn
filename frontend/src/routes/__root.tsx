import { useEffect } from 'react'
import type { QueryClient } from '@tanstack/react-query'
import { ReactQueryDevtools } from '@tanstack/react-query-devtools'
import {
  createRootRouteWithContext,
  Outlet,
  useRouter,
} from '@tanstack/react-router'
import { TanStackRouterDevtools } from '@tanstack/react-router-devtools'

import { loadSession } from '@/features/auth/api'
import { onSessionEnded } from '@/lib/session'

export type RouterContext = {
  queryClient: QueryClient
}

// 10.2: the root checks the session before every navigation and hands `me` to child
// routes; their beforeLoad guards (features/auth/guards.ts) redirect as needed.
export const Route = createRootRouteWithContext<RouterContext>()({
  beforeLoad: async ({ context }) => ({ me: await loadSession(context.queryClient) }),
  component: RootLayout,
})

function RootLayout() {
  return (
    <>
      <SessionWatcher />
      <Outlet />
      {import.meta.env.DEV ? (
        <>
          <TanStackRouterDevtools position="bottom-right" />
          <ReactQueryDevtools buttonPosition="bottom-left" />
        </>
      ) : null}
    </>
  )
}

/** When a refresh is refused mid-use (logged out elsewhere, password changed), go to /login. */
function SessionWatcher() {
  const router = useRouter()
  const { queryClient } = Route.useRouteContext()
  useEffect(
    () =>
      onSessionEnded(() => {
        queryClient.clear()
        void router.navigate({
          to: '/login',
          search: { redirect: router.state.location.href },
        })
      }),
    [router, queryClient],
  )
  return null
}
