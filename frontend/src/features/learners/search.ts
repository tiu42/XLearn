import { z } from 'zod'

import type { EnrollmentType } from '@/components/app/course/format'
import { optionalParam, textParam } from '@/lib/search-params'

import type { LearnerState } from './api'

/** /teach/courses/{id}/learners?state=&department=&type=&q= */
export type LearnersSearch = {
  state?: LearnerState
  department?: string
  type?: EnrollmentType
  q?: string
}

const state = optionalParam(z.enum(['ACTIVE', 'COMPLETED', 'OVERDUE', 'REMOVED']))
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
