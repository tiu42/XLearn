import { queryOptions } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { components } from '@/lib/api-client/client'
import { ApiError, toApiError } from '@/lib/problem'

export type Lesson = components['schemas']['LessonLearnerView']
export type Slide = components['schemas']['SlideLearnerView']

// It holds where to resume, and the content must not change while it is being studied.
const oncePerVisit = {
  gcTime: 0,
  staleTime: Infinity,
  retry: (failures: number, error: Error) =>
    failures < 1 && !(error instanceof ApiError && error.status < 500),
}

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
    ...oncePerVisit,
  })

export const lessonSlidesQuery = (lessonId: string) =>
  queryOptions({
    queryKey: ['lesson-slides', lessonId],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/lessons/{lessonId}/slides', {
        params: { path: { lessonId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data.slides
    },
    ...oncePerVisit,
  })
