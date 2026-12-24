import { createFileRoute } from '@tanstack/react-router'

import { NotificationsPage } from '@/features/notifications/NotificationsPage'

// Thông báo (Figma 318:15268, 377:22173).
export const Route = createFileRoute('/_learner/notifications')({
  component: () => <NotificationsPage space="LEARN" />,
})
