import { queryOptions, useMutation, useQueryClient, type QueryClient } from '@tanstack/react-query'

import { courseSummaryQuery } from '@/features/learners/api'
import { api } from '@/lib/api'
import type { components } from '@/lib/api-client/client'
import { ApiError, toApiError } from '@/lib/problem'

import { refreshLists } from '../api'

/** The outline and the version it was read at, to send back when saving (If-Match). */
export type Outline = components['schemas']['AuthoringOutline'] & { etag: string }
export type OutlineInput = components['schemas']['OutlineInput']
export type OutlineModule = components['schemas']['AuthoringModule']
export type OutlineLesson = components['schemas']['AuthoringOutlineLesson']
export type ArchivedLesson = components['schemas']['ArchivedLesson']
export type LessonType = components['schemas']['LessonType']

const outlineKey = (courseId: string) => ['authoring', 'outline', courseId]

function loaded(
  outline: components['schemas']['AuthoringOutline'],
  response: Response,
): Outline {
  return { ...outline, etag: response.headers.get('ETag') ?? '' }
}

export const outlineQuery = (courseId: string) =>
  queryOptions({
    queryKey: outlineKey(courseId),
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/authoring/courses/{courseId}/outline', {
        params: { path: { courseId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return loaded(data, response)
    },
    retryOnMount: false, // the route has just tried
    retry: (failures, error) =>
      failures < 1 && !(error instanceof ApiError && error.status < 500),
  })

/** What the page opens with. Never throws: the page shows what failed. */
export async function loadOutline(queryClient: QueryClient, courseId: string) {
  await Promise.all([
    queryClient.prefetchQuery(courseSummaryQuery(courseId)),
    queryClient.prefetchQuery(outlineQuery(courseId)),
  ])
}

/** After any change to the chapters or lessons: whatever else shows them. */
export function refreshContent(queryClient: QueryClient) {
  void queryClient.invalidateQueries({ queryKey: ['authoring', 'preview'] })
  void queryClient.invalidateQueries({ queryKey: ['lesson'] })
  // An open lesson form keeps what it has.
  void queryClient.invalidateQueries({ queryKey: ['authoring', 'lesson'], refetchType: 'none' })
  refreshLists(queryClient)
}

/** The whole outline in one go: all of it is saved, or nothing. */
export function useSaveOutline(courseId: string) {
  const queryClient = useQueryClient()
  const queryKey = outlineKey(courseId)
  return useMutation({
    mutationFn: async ({ input, etag }: { input: OutlineInput; etag: string }) => {
      const { data, error, response } = await api.PUT('/courses/{courseId}/outline', {
        params: { path: { courseId }, header: { 'If-Match': etag } },
        body: input,
      })
      if (!data) throw toApiError(response, error)
      await queryClient.cancelQueries({ queryKey })
      queryClient.setQueryData<Outline>(queryKey, loaded(data, response))
    },
    onSuccess: () => refreshContent(queryClient),
  })
}
