import { z } from 'zod'

import { optionalParam, textParam } from '@/lib/search-params'

import type { ExamState } from './api'

/** /exams?state=&q= */
export type ExamsSearch = {
  state?: ExamState
  q?: string
}

const state = optionalParam(z.enum(['UPCOMING', 'ONGOING', 'ENDED']))

export function parseExamsSearch(search: Record<string, unknown>): ExamsSearch {
  return { state: state(search.state), q: textParam(search.q) }
}
