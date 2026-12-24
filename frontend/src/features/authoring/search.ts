import { z } from 'zod'

import { optionalParam, textParam } from '@/lib/search-params'

import type { CourseStatus } from './api'

/**
 * /teach/courses?status=&category=&q= — status AWAITING: a request to publish waits.
 */
export type AuthoringCoursesSearch = {
  status?: CourseStatus | 'AWAITING'
  category?: string
  q?: string
}

const status = optionalParam(z.enum(['PUBLISHED', 'DRAFT', 'ARCHIVED', 'AWAITING']))
const category = optionalParam(z.uuid())

export function parseAuthoringCoursesSearch(
  search: Record<string, unknown>,
): AuthoringCoursesSearch {
  return {
    status: status(search.status),
    category: category(search.category),
    q: textParam(search.q),
  }
}
