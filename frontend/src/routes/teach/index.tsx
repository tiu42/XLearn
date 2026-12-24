import { createFileRoute } from '@tanstack/react-router'

import { teachingHomeQuery } from '@/features/home/api'
import { TeachingHomePage } from '@/features/home/TeachingHomePage'

// SCR-I01 Trang chủ giảng dạy.
export const Route = createFileRoute('/teach/')({
  loader: ({ context }) => {
    void context.queryClient.prefetchQuery(teachingHomeQuery)
  },
  component: TeachingHomeRoute,
})

function TeachingHomeRoute() {
  return <TeachingHomePage me={Route.useRouteContext().me} />
}
