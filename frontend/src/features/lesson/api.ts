import { queryOptions } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { components } from '@/lib/api-client/client'
import { ApiError, toApiError } from '@/lib/problem'

export type Lesson = components['schemas']['LessonLearnerView']

export const lessonQuery = (lessonId: string) =>
  queryOptions({
    queryKey: ['lesson', lessonId],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/lessons/{lessonId}', {
        params: { path: { lessonId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    // Asked once per visit: it holds where to resume, and the text must not change while
    // it is being read.
    gcTime: 0,
    staleTime: Infinity,
    retry: (failures, error) =>
      failures < 1 && !(error instanceof ApiError && error.status < 500),
  })
