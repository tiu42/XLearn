import { createFileRoute } from '@tanstack/react-router'

import { PageHeader } from '@/components/app/PageHeader'

// SCR-L01 Trang chủ — placeholder.
export const Route = createFileRoute('/_learner/')({
  component: () => <PageHeader title="Trang chủ" description="Không gian Học tập." />,
})
