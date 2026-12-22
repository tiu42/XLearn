import { createFileRoute } from '@tanstack/react-router'

import { DepartmentsPage } from '@/features/admin-org/DepartmentsPage'

// SCR-A04 Phòng ban (UC-22 step 1).
export const Route = createFileRoute('/admin/departments')({
  component: DepartmentsPage,
})
