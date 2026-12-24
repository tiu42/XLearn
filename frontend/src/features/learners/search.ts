import { z } from 'zod'

import type { EnrollmentType } from '@/components/app/course/format'
import { optionalParam, textParam } from '@/lib/search-params'

/** The tabs: everyone not removed is in exactly one, as in the course's report. */
export type LearnerTab = 'NOT_STARTED' | 'IN_PROGRESS' | 'OVERDUE' | 'COMPLETED' | 'REMOVED'

/** /teach/courses/{id}/learners?state=&department=&type=&q= */
export type LearnersSearch = {
  state?: LearnerTab
  department?: string
  type?: EnrollmentType
  q?: string
}

const state = optionalParam(
  z.enum(['NOT_STARTED', 'IN_PROGRESS', 'OVERDUE', 'COMPLETED', 'REMOVED']),
)
const department = optionalParam(z.uuid())
const type = optionalParam(z.enum(['ASSIGNED', 'SELF']))

export function parseLearnersSearch(search: Record<string, unknown>): LearnersSearch {
  return {
    state: state(search.state),
    department: department(search.department),
    type: type(search.type),
    q: textParam(search.q),
  }
}
