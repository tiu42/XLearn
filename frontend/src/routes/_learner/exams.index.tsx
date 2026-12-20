import { createFileRoute } from '@tanstack/react-router'

import { ExamListPage } from '@/features/exam/ExamListPage'
import { parseExamsSearch } from '@/features/exam/search'

// SCR-L10 Kỳ thi (UC-09).
export const Route = createFileRoute('/_learner/exams/')({
  validateSearch: parseExamsSearch,
  component: ExamsRoute,
})

function ExamsRoute() {
  const navigate = Route.useNavigate()
  return (
    <ExamListPage
      search={Route.useSearch()}
      onSearchChange={(patch) =>
        void navigate({ search: (prev) => ({ ...prev, ...patch }), replace: true })
      }
    />
  )
}
