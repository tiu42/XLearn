import { createFileRoute } from '@tanstack/react-router'

import { ImportUsersPage } from '@/features/admin-users/ImportUsersPage'

// SCR-A05 Nhập người dùng từ Excel (UC-22 2a).
export const Route = createFileRoute('/admin/users/import')({
  component: ImportUsersPage,
})
