import { createFileRoute } from '@tanstack/react-router'

import { loadExam } from '@/features/exam-authoring/api'
import { ExamSkeleton } from '@/features/exam-authoring/ExamPage'
import { SettingsPage } from '@/features/exam-authoring/SettingsPage'

// SCR-I11 (UC-20), tab "Cấu hình".
export const Route = createFileRoute('/teach/exams/$examId/')({
  // The other tab stays on screen until this is there; the skeleton shows only after 1 s.
  loader: {
    staleReloadMode: 'blocking',
    handler: ({ context, params }) => loadExam(context.queryClient, params.examId),
  },
  preloadStaleTime: 0, // the queries know what is fresh
  pendingComponent: ExamSkeleton,
  component: ExamRoute,
})

function ExamRoute() {
  const { examId } = Route.useParams()
  return <SettingsPage key={examId} examId={examId} />
}
