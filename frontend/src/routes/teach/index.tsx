import { createFileRoute } from '@tanstack/react-router'

import { PageHeader } from '@/components/app/PageHeader'

// SCR-I01 — placeholder.
export const Route = createFileRoute('/teach/')({
  component: () => <PageHeader title="Trang chủ" description="Không gian Giảng dạy." />,
})
