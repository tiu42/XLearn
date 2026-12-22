import { useNavigate } from '@tanstack/react-router'

import type { Place } from './place'

/** Back to the list once a question is written; leaving is no longer guarded. */
export function useBackToList(place: Place) {
  const navigate = useNavigate()
  return () =>
    void (place.kind === 'course'
      ? navigate({
          to: '/teach/courses/$courseId/questions',
          params: { courseId: place.courseId },
          ignoreBlocker: true,
        })
      : navigate({
          to: '/teach/exams/$examId/bank',
          params: { examId: place.examId },
          ignoreBlocker: true,
        }))
}
