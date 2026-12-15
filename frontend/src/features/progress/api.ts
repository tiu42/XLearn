import { keepPreviousData, queryOptions } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { components, paths } from '@/lib/api-client/client'
import { toApiError } from '@/lib/problem'

export type EnrollmentRow = components['schemas']['EnrollmentRow']
export type LearningStatus = components['schemas']['LearningStatus']
export type MyEnrollmentsParams = NonNullable<
  paths['/me/enrollments']['get']['parameters']['query']
>

export const myEnrollmentsQuery = (params: MyEnrollmentsParams) =>
  queryOptions({
    queryKey: ['me', 'enrollments', params],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/me/enrollments', {
        params: { query: params },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    placeholderData: keepPreviousData,
  })
