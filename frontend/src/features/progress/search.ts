import { z } from 'zod'

import { optionalParam, textParam, viewParam } from '@/lib/search-params'

import type { LearningStatus } from './api'

/** /my-courses?status= (4.5) */
export type MyCoursesSearch = {
  status?: LearningStatus
  q?: string
  view?: 'list'
}

const status = optionalParam(z.enum(['NOT_STARTED', 'IN_PROGRESS', 'COMPLETED']))

export function parseMyCoursesSearch(search: Record<string, unknown>): MyCoursesSearch {
  return {
    status: status(search.status),
    q: textParam(search.q),
    view: viewParam(search.view),
  }
}
