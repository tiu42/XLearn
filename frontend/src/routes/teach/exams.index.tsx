import { createFileRoute } from '@tanstack/react-router'

import { ExamListPage } from '@/features/exam-authoring/ExamListPage'
import { parseExamsSearch } from '@/features/exam-authoring/search'

// SCR-I10 Kỳ thi (UC-20).
export const Route = createFileRoute('/teach/exams/')({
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
