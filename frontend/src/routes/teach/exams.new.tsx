import { createFileRoute, redirect } from '@tanstack/react-router'

import { isTrainingManager } from '@/features/auth/api'
import { CreateExamPage } from '@/features/exam-authoring/CreateExamPage'

// UC-20 step 1, for a training manager (22/12/2026).
export const Route = createFileRoute('/teach/exams/new')({
  beforeLoad: ({ context }) => {
    if (!isTrainingManager(context.me)) throw redirect({ to: '/teach/exams' })
  },
  component: CreateExamPage,
})
