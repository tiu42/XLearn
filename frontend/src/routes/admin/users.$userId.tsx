import { createFileRoute } from '@tanstack/react-router'

import { UserDetailPage } from '@/features/admin-users/UserDetailPage'

// SCR-A03 Chi tiết người dùng (UC-22).
export const Route = createFileRoute('/admin/users/$userId')({
  component: UserRoute,
})

function UserRoute() {
  const { userId } = Route.useParams()
  return <UserDetailPage key={userId} userId={userId} />
}
