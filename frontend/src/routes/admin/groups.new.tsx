import { createFileRoute } from '@tanstack/react-router'

import { NewGroupPage } from '@/features/admin-groups/GroupEditorPage'

// SCR-A14 Tạo nhóm (UC-22 step 5).
export const Route = createFileRoute('/admin/groups/new')({
  component: NewGroupPage,
})
