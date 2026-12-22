import { createFileRoute } from '@tanstack/react-router'

import { JobTitlesPage } from '@/features/admin-org/JobTitlesPage'

// SCR-A04 Chức danh (UC-22 step 1).
export const Route = createFileRoute('/admin/job-titles')({
  component: JobTitlesPage,
})
