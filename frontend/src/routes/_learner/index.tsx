import { createFileRoute, redirect } from '@tanstack/react-router'

import { isOpeningApp } from '@/components/app/space-memory'
import { homePathFor } from '@/features/auth/api'
import { learnerHomeQuery } from '@/features/home/api'
import { LearnerHomePage } from '@/features/home/LearnerHomePage'

// SCR-L01 Trang chủ.
export const Route = createFileRoute('/_learner/')({
  // The app opens in the space of the user's highest role (24/12/2026).
  beforeLoad: ({ context }) => {
    const home = homePathFor(context.me)
    if (home !== '/' && isOpeningApp()) throw redirect({ to: home, replace: true })
  },
  loader: ({ context }) => {
    void context.queryClient.prefetchQuery(learnerHomeQuery)
  },
  component: LearnerHomeRoute,
})

function LearnerHomeRoute() {
  return <LearnerHomePage me={Route.useRouteContext().me} />
}
