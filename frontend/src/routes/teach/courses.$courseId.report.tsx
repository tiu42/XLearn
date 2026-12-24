import { createFileRoute } from '@tanstack/react-router'

import { loadReport } from '@/features/reports/api'
import { ReportPage } from '@/features/reports/ReportPage'
import { parseReportSearch } from '@/features/reports/search'

// UC-21: the report of a course.
export const Route = createFileRoute('/teach/courses/$courseId/report')({
  validateSearch: parseReportSearch,
  // The other tab stays on screen until this is there.
  loader: {
    staleReloadMode: 'blocking',
    handler: ({ context, params, location }) =>
      loadReport(context.queryClient, params.courseId, parseReportSearch(location.search)),
  },
  preloadStaleTime: 0, // the queries know what is fresh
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
