import { createFileRoute } from '@tanstack/react-router'

import { LearnerReportPage } from '@/features/reports/LearnerReportPage'

// UC-21 step 4: one learner of a course (Figma 351:20106).
export const Route = createFileRoute('/teach/courses/$courseId/report_/learners/$userId')({
  component: LearnerReportRoute,
})

function LearnerReportRoute() {
  const { courseId, userId } = Route.useParams()
  return <LearnerReportPage key={userId} courseId={courseId} userId={userId} />
}
