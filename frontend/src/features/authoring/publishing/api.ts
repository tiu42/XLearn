import { useMutation, useQueryClient } from '@tanstack/react-query'

import { courseSummaryQuery } from '@/features/learners/api'
import { api } from '@/lib/api'
import type { components } from '@/lib/api-client/client'
import { toApiError } from '@/lib/problem'

import type { AuthoringCourse } from '../api'
import { outlineQuery, refreshContent } from '../outline/api'

export type PublishCheck = components['schemas']['PublishCheck']
export type PublishIssue = components['schemas']['PublishIssue']
export type PublishRequest = components['schemas']['PublishRequest']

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

/** After a request to publish changed: the course as the server now has it. */
function useCourseChange(courseId: string, send: (note: string | null) => Promise<AuthoringCourse>) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (note: string | null) => {
      const course = await send(note)
      queryClient.setQueryData(courseSummaryQuery(courseId).queryKey, course)
      return course
    },
    onSuccess: async () => {
      refreshContent(queryClient)
      void queryClient.invalidateQueries({ queryKey: ['authoring', 'bank', courseId] })
      await queryClient.invalidateQueries({ queryKey: outlineQuery(courseId).queryKey })
    },
  })
}

/** An invited instructor asks the owner to publish (22/12/2026). */
export function useRequestPublishing(courseId: string) {
  return useCourseChange(courseId, async (note) => {
    const { data, error, response } = await api.POST('/courses/{courseId}/publish-requests', {
      params: { path: { courseId } },
      body: { note },
    })
    if (!data) throw toApiError(response, error)
    return data
  })
}

export function useWithdrawRequest(courseId: string, requestId: string) {
  return useCourseChange(courseId, async () => {
    const { data, error, response } = await api.POST(
      '/course-publish-requests/{requestId}/withdraw',
      { params: { path: { requestId } } },
    )
    if (!data) throw toApiError(response, error)
    return data
  })
}

export function useApproveRequest(courseId: string, requestId: string) {
  return useCourseChange(courseId, async (note) => {
    const { data, error, response } = await api.POST(
      '/course-publish-requests/{requestId}/approve',
      { params: { path: { requestId } }, body: { note } },
    )
    if (!data) throw toApiError(response, error)
    return data
  })
}

export function useRejectRequest(courseId: string, requestId: string) {
  return useCourseChange(courseId, async (note) => {
    const { data, error, response } = await api.POST(
      '/course-publish-requests/{requestId}/reject',
      { params: { path: { requestId } }, body: { note: note ?? '' } },
    )
    if (!data) throw toApiError(response, error)
    return data
  })
}
