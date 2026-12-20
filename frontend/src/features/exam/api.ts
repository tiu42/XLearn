import { keepPreviousData, queryOptions } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { components, paths } from '@/lib/api-client/client'
import { toApiError } from '@/lib/problem'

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
