import { createFileRoute } from '@tanstack/react-router'

import { AdminHomePage } from '@/features/home/AdminHomePage'
import { adminOverviewQuery } from '@/features/home/api'

// SCR-A01 Tổng quan hệ thống.
export const Route = createFileRoute('/admin/')({
  loader: ({ context }) => {
    void context.queryClient.prefetchQuery(adminOverviewQuery)
  },
  component: AdminHomePage,
})
