import { createFileRoute } from '@tanstack/react-router'

import { CreateUserPage } from '@/features/admin-users/CreateUserPage'

// SCR-A02 Thêm người dùng (UC-22 step 2).
export const Route = createFileRoute('/admin/users/new')({
  component: CreateUserPage,
})
