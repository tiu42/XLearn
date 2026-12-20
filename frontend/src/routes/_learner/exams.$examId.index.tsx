import { createFileRoute, Link } from '@tanstack/react-router'
import { ClipboardCheck } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { Button } from '@/components/ui/button'

// SCR-L20 Chi tiết kỳ thi (UC-10): a placeholder until UC-10 is built, so the exam list
// has somewhere to go.
export const Route = createFileRoute('/_learner/exams/$examId/')({
  component: ExamDetailPlaceholder,
})

function ExamDetailPlaceholder() {
  return (
    <EmptyState
      icon={<ClipboardCheck />}
      title="Trang chi tiết kỳ thi đang được xây dựng"
      description="Quy chế kỳ thi và nút bắt đầu làm bài sẽ có ở đây."
      action={
        <Button asChild variant="outline" size="m" className="bg-surface">
          <Link to="/exams">Về danh sách kỳ thi</Link>
        </Button>
      }
    />
  )
}
