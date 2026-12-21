import { z } from 'zod'

import { optionalParam, textParam } from '@/lib/search-params'

import type { AuthoringExamState, CandidateState } from './api'

/** /teach/exams?state=&course=&q= */
export type ExamsSearch = { state?: AuthoringExamState; course?: string; q?: string }

const state = optionalParam(z.enum(['DRAFT', 'UPCOMING', 'ONGOING', 'ENDED', 'ARCHIVED']))
const course = optionalParam(z.uuid())

export function parseExamsSearch(search: Record<string, unknown>): ExamsSearch {
  return { state: state(search.state), course: course(search.course), q: textParam(search.q) }
}

/** /teach/exams/{id}/attempts?state=&q= */
export type CandidatesSearch = { state?: CandidateState; q?: string }

const candidate = optionalParam(z.enum(['PENDING_GRADING', 'IN_PROGRESS', 'GRADED', 'NOT_STARTED']))

export function parseCandidatesSearch(search: Record<string, unknown>): CandidatesSearch {
  return { state: candidate(search.state), q: textParam(search.q) }
}
