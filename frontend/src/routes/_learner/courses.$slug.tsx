import { createFileRoute } from '@tanstack/react-router'

import { PageHeader } from '@/components/app/PageHeader'

// SCR-L03 Chi tiết khóa học (UC-03) — placeholder.
export const Route = createFileRoute('/_learner/courses/$slug')({
  component: () => (
    <PageHeader title="Chi tiết khóa học" description="Trang này đang được xây dựng." />
  ),
})
