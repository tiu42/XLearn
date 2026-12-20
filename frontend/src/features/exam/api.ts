import { keepPreviousData, queryOptions } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { components, paths } from '@/lib/api-client/client'
import { ApiError, toApiError } from '@/lib/problem'

export type MyExamRow = components['schemas']['MyExamRow']
export type ExamState = components['schemas']['ExamState']
export type MyExamsParams = NonNullable<paths['/me/exams']['get']['parameters']['query']>

export const myExamsQuery = (params: MyExamsParams) =>
  queryOptions({
    queryKey: ['me', 'exams', params],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/me/exams', {
        params: { query: params },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    placeholderData: keepPreviousData,
  })

export type ExamLearnerView = components['schemas']['ExamLearnerView']
export type MyExamAttempt = components['schemas']['MyExamAttempt']

/** Neither retried nor kept stale: a 404 or SEB_REQUIRED answer does not change on retry. */
export const examDetailQuery = (examId: string) =>
  queryOptions({
    queryKey: ['exams', examId],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/exams/{examId}', {
        params: { path: { examId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 1,
  })

/** The exam's title when the API refuses it outside Safe Exam Browser (UC-10 3b), else null. */
export function sebRequiredTitle(error: unknown): string | null {
  if (!(error instanceof ApiError) || error.code !== 'SEB_REQUIRED') return null
  const title = (error.problem as { examTitle?: unknown } | null)?.examTitle
  return typeof title === 'string' ? title : ''
}
