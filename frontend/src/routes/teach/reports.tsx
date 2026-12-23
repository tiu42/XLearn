import { createFileRoute } from '@tanstack/react-router'

import { ReportCoursesPage } from '@/features/reports/ReportCoursesPage'

// "Báo cáo" of the sidebar (UC-21 step 1): pick a course.
export const Route = createFileRoute('/teach/reports')({
  component: ReportCoursesPage,
})
