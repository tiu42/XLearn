import { z } from 'zod'

import type { EnrollmentType } from '@/components/app/course/format'
import { optionalParam, textParam, viewParam } from '@/lib/search-params'

import type { LearningStatus } from './api'

/** /my-courses?status= (4.5) */
export type MyCoursesSearch = {
  status?: LearningStatus
  q?: string
  type?: EnrollmentType
  view?: 'list'
}

const status = optionalParam(z.enum(['NOT_STARTED', 'IN_PROGRESS', 'COMPLETED']))
const type = optionalParam(z.enum(['SELF', 'ASSIGNED']))

export function parseMyCoursesSearch(search: Record<string, unknown>): MyCoursesSearch {
  return {
    status: status(search.status),
    q: textParam(search.q),
    type: type(search.type),
    view: viewParam(search.view),
  }
}
