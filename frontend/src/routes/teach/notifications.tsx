import { createFileRoute } from '@tanstack/react-router'

import { NotificationsPage } from '@/features/notifications/NotificationsPage'

// The same page as the Learning space's, with what concerns teaching only.
export const Route = createFileRoute('/teach/notifications')({
  component: () => <NotificationsPage space="TEACH" />,
})
