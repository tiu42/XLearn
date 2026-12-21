import { createFileRoute } from '@tanstack/react-router'

import { CreateExamPage } from '@/features/exam-authoring/CreateExamPage'

// UC-20 step 1.
export const Route = createFileRoute('/teach/exams/new')({
  component: CreateExamPage,
})
