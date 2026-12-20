import { createFileRoute, Link } from '@tanstack/react-router'
import { ClipboardCheck } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { Button } from '@/components/ui/button'

// SCR-L11 Làm bài thi (UC-11): a placeholder until UC-11 is built, so "Bắt đầu làm bài" on the
// exam detail has somewhere to go. UC-11 moves it to a layout without the AI panel (10.2).
export const Route = createFileRoute('/_learner/exams/$examId/attempt')({
  component: ExamAttemptPlaceholder,
})

function ExamAttemptPlaceholder() {
  const { examId } = Route.useParams()
  return (
    <EmptyState
      icon={<ClipboardCheck />}
      title="Trang làm bài thi đang được xây dựng"
      description="Xác nhận bắt đầu, đồng hồ và đề thi sẽ có ở đây."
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
