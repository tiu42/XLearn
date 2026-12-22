import { z } from 'zod'

import { optionalParam, textParam } from '@/lib/search-params'

import type { CourseStatus } from './api'

/**
 * /teach/courses?status=&category=&q=&scope= — status AWAITING: a request to publish waits;
 * scope ALL: every course, for a training manager (22/12/2026).
 */
export type AuthoringCoursesSearch = {
  status?: CourseStatus | 'AWAITING'
  category?: string
  q?: string
  scope?: 'ALL'
}

const status = optionalParam(z.enum(['PUBLISHED', 'DRAFT', 'ARCHIVED', 'AWAITING']))
const category = optionalParam(z.uuid())
const scope = optionalParam(z.enum(['ALL']))

export function parseAuthoringCoursesSearch(
  search: Record<string, unknown>,
): AuthoringCoursesSearch {
  return {
    status: status(search.status),
    category: category(search.category),
    q: textParam(search.q),
    scope: scope(search.scope),
  }
}
