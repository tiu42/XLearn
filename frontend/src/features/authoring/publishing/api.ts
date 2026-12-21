import { useMutation, useQueryClient } from '@tanstack/react-query'

import { courseSummaryQuery } from '@/features/learners/api'
import { api } from '@/lib/api'
import type { components } from '@/lib/api-client/client'
import { toApiError } from '@/lib/problem'

import { outlineQuery, refreshContent } from '../outline/api'

export type PublishCheck = components['schemas']['PublishCheck']
export type PublishIssue = components['schemas']['PublishIssue']

/** Asked for on a click, never kept: a video may finish processing at any time. */
export function usePublishCheck(courseId: string) {
  return useMutation({
    mutationFn: async (): Promise<PublishCheck> => {
      const { data, error, response } = await api.GET(
        '/authoring/courses/{courseId}/publish-check',
        { params: { path: { courseId } } },
      )
      if (!data) throw toApiError(response, error)
      return data
    },
  })
}

export function usePublishCourse(courseId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async () => {
      const { data, error, response } = await api.POST('/courses/{courseId}/publish', {
        params: { path: { courseId } },
      })
      if (!data) throw toApiError(response, error)
      queryClient.setQueryData(courseSummaryQuery(courseId).queryKey, data)
    },
    onSuccess: async () => {
      refreshContent(queryClient)
      // In-video questions written in a lesson are in the bank from now on.
      void queryClient.invalidateQueries({ queryKey: ['authoring', 'bank', courseId] })
      await queryClient.invalidateQueries({ queryKey: outlineQuery(courseId).queryKey })
    },
  })
}
