import { createFileRoute, Link } from '@tanstack/react-router'
import { ClipboardCheck } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { Button } from '@/components/ui/button'

// SCR-L12 Kết quả thi (UC-12): a placeholder until UC-12 is built, so "Xem kết quả" on the
// exam detail has somewhere to go.
export const Route = createFileRoute('/_learner/exams/$examId/results')({
  component: ExamResultsPlaceholder,
})

function ExamResultsPlaceholder() {
  const { examId } = Route.useParams()
  return (
    <EmptyState
      icon={<ClipboardCheck />}
      title="Trang kết quả thi đang được xây dựng"
      description="Điểm từng lượt và phần xem lại bài làm sẽ có ở đây."
      action={
        <Button asChild variant="outline" size="m" className="bg-surface">
          <Link to="/exams/$examId" params={{ examId }}>
            Về chi tiết kỳ thi
          </Link>
        </Button>
      }
    />
  )
}
