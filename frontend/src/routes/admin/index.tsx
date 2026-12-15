import { createFileRoute } from '@tanstack/react-router'

import { PageHeader } from '@/components/app/PageHeader'

// SCR-A01 Tổng quan hệ thống — placeholder.
export const Route = createFileRoute('/admin/')({
  component: () => <PageHeader title="Tổng quan" description="Không gian Quản trị." />,
})
