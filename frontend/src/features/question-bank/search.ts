import { z } from 'zod'

import { optionalParam, textParam } from '@/lib/search-params'

import type { Difficulty, QuestionStatus, QuestionType, Source, Usage } from './api'

/** /teach/courses/{id}/questions, /teach/exams/{id}/bank:
 * ?topic=&type=&difficulty=&status=&source=&usage=&q= */
export type QuestionsSearch = {
  topic?: string
  type?: QuestionType
  difficulty?: Difficulty
  status?: QuestionStatus
  source?: Source
  usage?: Usage
  q?: string
}

const topic = optionalParam(z.uuid())
const type = optionalParam(z.enum(['SINGLE', 'MULTI', 'TRUE_FALSE', 'FILL', 'SHORT_TEXT']))
const difficulty = optionalParam(z.enum(['EASY', 'MEDIUM', 'HARD']))
const status = optionalParam(z.enum(['DRAFT', 'APPROVED', 'REJECTED', 'RETIRED']))
const source = optionalParam(z.enum(['MANUAL', 'AI', 'IMPORT']))
const usage = optionalParam(z.enum(['PRACTICE', 'EXAM', 'BOTH']))

export function parseQuestionsSearch(search: Record<string, unknown>): QuestionsSearch {
  return {
    topic: topic(search.topic),
    type: type(search.type),
    difficulty: difficulty(search.difficulty),
    status: status(search.status),
    source: source(search.source),
    usage: usage(search.usage),
    q: textParam(search.q),
  }
}
