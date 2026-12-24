import { z } from 'zod'

import { optionalParam, textParam } from '@/lib/search-params'

import type { AuthoringExamState } from './api'

/** /teach/exams?state=&course=&q= */
export type ExamsSearch = { state?: AuthoringExamState; course?: string; q?: string }

const state = optionalParam(z.enum(['DRAFT', 'UPCOMING', 'ONGOING', 'ENDED', 'ARCHIVED']))
const course = optionalParam(z.uuid())

export function parseExamsSearch(search: Record<string, unknown>): ExamsSearch {
  return { state: state(search.state), course: course(search.course), q: textParam(search.q) }
}

/** /teach/exams/{id}/candidates?state=&q= */
export type ExamCandidatesSearch = { state?: 'IN_PROGRESS' | 'NOT_STARTED'; q?: string }

const taking = optionalParam(z.enum(['IN_PROGRESS', 'NOT_STARTED']))

export function parseExamCandidatesSearch(search: Record<string, unknown>): ExamCandidatesSearch {
  return { state: taking(search.state), q: textParam(search.q) }
}

/** /teach/exams/{id}/attempts?state=&q= */
export type AttemptsSearch = { state?: 'PENDING_GRADING' | 'GRADED'; q?: string }

const graded = optionalParam(z.enum(['PENDING_GRADING', 'GRADED']))

export function parseAttemptsSearch(search: Record<string, unknown>): AttemptsSearch {
  return { state: graded(search.state), q: textParam(search.q) }
}
