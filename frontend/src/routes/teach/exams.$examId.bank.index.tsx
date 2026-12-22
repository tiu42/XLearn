import { createFileRoute } from '@tanstack/react-router'

import { authoringExamQuery, examBank, loadExam } from '@/features/exam-authoring/api'
import { ExamBankPage } from '@/features/exam-authoring/BankPages'
import { ExamSkeleton } from '@/features/exam-authoring/ExamPage'
import { loadQuestions } from '@/features/question-bank/api'
import { parseQuestionsSearch } from '@/features/question-bank/search'

// Tab "Ngân hàng câu hỏi" of an exam: its course's bank, or its own without a course.
export const Route = createFileRoute('/teach/exams/$examId/bank/')({
  validateSearch: parseQuestionsSearch,
  // The other tab stays on screen until this is there; the skeleton shows only after 1 s.
  loader: {
    staleReloadMode: 'blocking',
    handler: async ({ context: { queryClient }, params: { examId }, location }) => {
      await loadExam(queryClient, examId)
      const loaded = queryClient.getQueryData(authoringExamQuery(examId).queryKey)
      if (loaded) {
        const search = parseQuestionsSearch(location.search)
        await loadQuestions(queryClient, examBank(loaded.exam), search)
      }
    },
  },
  preloadStaleTime: 0, // the queries know what is fresh
  pendingComponent: ExamSkeleton,
  component: BankRoute,
})

function BankRoute() {
  const { examId } = Route.useParams()
  const navigate = Route.useNavigate()
  return (
    <ExamBankPage
      key={examId}
      examId={examId}
      search={Route.useSearch()}
      onSearchChange={(patch) =>
        void navigate({ search: (prev) => ({ ...prev, ...patch }), replace: true })
      }
    />
  )
}
