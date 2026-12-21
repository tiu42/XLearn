import { z } from 'zod'

import { optionalParam, textParam } from '@/lib/search-params'

import type { CourseStatus } from './api'

/** /teach/courses?status=&category=&q= */
export type AuthoringCoursesSearch = {
  status?: CourseStatus
  category?: string
  q?: string
}

const status = optionalParam(z.enum(['PUBLISHED', 'DRAFT', 'ARCHIVED']))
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
