import { createFileRoute } from '@tanstack/react-router'

import { ReportPage } from '@/features/reports/ReportPage'
import { parseReportSearch } from '@/features/reports/search'

// UC-21: the report of a course (Figma 351:19203, 351:19651).
export const Route = createFileRoute('/teach/courses/$courseId/report')({
  validateSearch: parseReportSearch,
  component: ReportRoute,
})

function ReportRoute() {
  const { courseId } = Route.useParams()
  const navigate = Route.useNavigate()
  return (
    <ReportPage
      key={courseId}
      courseId={courseId}
      search={Route.useSearch()}
      onSearchChange={(patch) =>
        void navigate({ search: (prev) => ({ ...prev, ...patch }), replace: true })
      }
    />
  )
}
