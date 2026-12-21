import { createFileRoute } from '@tanstack/react-router'

import { ChooseCoursePage } from '@/features/question-bank/ChooseCoursePage'

// The bank lives inside each course; the sidebar item leads to a choice of course.
export const Route = createFileRoute('/teach/question-bank')({ component: ChooseCoursePage })
