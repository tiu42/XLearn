import { keepPreviousData, queryOptions } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { components } from '@/lib/api-client/client'
import { toApiError } from '@/lib/problem'

export type QuestionChoice = components['schemas']['CheckpointQuestionChoices']['items'][number]

/** The questions of the course that can be asked in a video; the newest 50 that match. */
export const checkpointQuestionsQuery = (courseId: string, q: string, topicId: string) =>
  queryOptions({
    queryKey: ['authoring', 'checkpoint-questions', courseId, q, topicId],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/courses/{courseId}/checkpoint-questions', {
        params: {
          path: { courseId },
          query: { q: q || undefined, topicId: topicId || undefined },
        },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    placeholderData: keepPreviousData,
  })
