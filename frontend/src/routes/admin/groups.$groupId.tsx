import { createFileRoute } from '@tanstack/react-router'

import { GroupPage } from '@/features/admin-groups/GroupEditorPage'

// SCR-A14 Chi tiết nhóm (UC-22 step 5).
export const Route = createFileRoute('/admin/groups/$groupId')({
  component: GroupRoute,
})

function GroupRoute() {
  const { groupId } = Route.useParams()
  return <GroupPage key={groupId} groupId={groupId} />
}
