import { z } from 'zod'

import type { CourseLevel } from '@/components/app/course/format'
import { optionalParam, textParam, viewParam } from '@/lib/search-params'

export const DURATIONS = [30, 60, 120] as const

/** /courses?category=&q=… (4.5); `category` is a slug. */
export type CatalogSearch = {
  category?: string
  q?: string
  level?: CourseLevel
  maxMinutes?: (typeof DURATIONS)[number]
  view?: 'list'
}

const level = optionalParam(z.enum(['BASIC', 'INTERMEDIATE', 'ADVANCED']))
const maxMinutes = optionalParam(z.literal(DURATIONS))

export function parseCatalogSearch(search: Record<string, unknown>): CatalogSearch {
  return {
    category: textParam(search.category),
    q: textParam(search.q),
    level: level(search.level),
    maxMinutes: maxMinutes(search.maxMinutes),
    view: viewParam(search.view),
  }
}
