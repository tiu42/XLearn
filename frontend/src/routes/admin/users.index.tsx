import { createFileRoute } from '@tanstack/react-router'

import { parseUsersSearch } from '@/features/admin-users/search'
import { UserListPage } from '@/features/admin-users/UserListPage'

// SCR-A02 Người dùng (UC-22).
export const Route = createFileRoute('/admin/users/')({
  validateSearch: parseUsersSearch,
  component: UsersRoute,
})

function UsersRoute() {
  const navigate = Route.useNavigate()
  return (
    <UserListPage
      search={Route.useSearch()}
      onSearchChange={(patch) =>
        void navigate({ search: (prev) => ({ ...prev, ...patch }), replace: true })
      }
    />
  )
}
