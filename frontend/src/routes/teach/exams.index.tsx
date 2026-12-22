import { createFileRoute } from '@tanstack/react-router'

import { isTrainingManager } from '@/features/auth/api'
import { ExamListPage } from '@/features/exam-authoring/ExamListPage'
import { parseExamsSearch } from '@/features/exam-authoring/search'

// SCR-I10 Kỳ thi (UC-20).
export const Route = createFileRoute('/teach/exams/')({
  validateSearch: parseExamsSearch,
  component: ExamsRoute,
})

function ExamsRoute() {
  const navigate = Route.useNavigate()
  const { me } = Route.useRouteContext()
  return (
    <ExamListPage
      manager={isTrainingManager(me)}
      search={Route.useSearch()}
      onSearchChange={(patch) =>
        void navigate({ search: (prev) => ({ ...prev, ...patch }), replace: true })
      }
    />
  )
}
