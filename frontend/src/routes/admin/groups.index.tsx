import { createFileRoute } from '@tanstack/react-router'

import { GroupListPage } from '@/features/admin-groups/GroupListPage'

// SCR-A13 Nhóm người dùng (UC-22 step 5).
export const Route = createFileRoute('/admin/groups/')({
  component: GroupListPage,
})
