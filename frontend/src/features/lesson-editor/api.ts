import { queryOptions, useMutation, useQueryClient, type QueryClient } from '@tanstack/react-query'

import { outlineQuery, refreshContent } from '@/features/authoring/outline/api'
import { api } from '@/lib/api'
import type { components } from '@/lib/api-client/client'
import { ApiError, toApiError } from '@/lib/problem'

export type AuthoringLesson = components['schemas']['AuthoringLesson']
export type LessonPatch = components['schemas']['LessonPatch']

/** The lesson and the version it was read at, to send back when saving (If-Match). */
export type LoadedLesson = { lesson: AuthoringLesson; etag: string }

function loaded(lesson: AuthoringLesson, response: Response): LoadedLesson {
  return { lesson, etag: response.headers.get('ETag') ?? '' }
}

/** Read by the route before the form opens, and never behind the back of someone typing in it. */
export const authoringLessonQuery = (lessonId: string) =>
  queryOptions({
    queryKey: ['authoring', 'lesson', lessonId],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/authoring/lessons/{lessonId}', {
        params: { path: { lessonId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return loaded(data, response)
    },
    gcTime: 60_000,
    refetchOnMount: false,
    retryOnMount: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    retry: (failures, error) =>
      failures < 1 && !(error instanceof ApiError && error.status < 500),
  })

/** The lesson as it is now, and the course around it. Leaves an open form alone. Never throws. */
export async function loadLessonForm(queryClient: QueryClient, lessonId: string) {
  const options = authoringLessonQuery(lessonId)
  if (queryClient.getQueryCache().find({ queryKey: options.queryKey })?.isActive()) return
  await queryClient.prefetchQuery({ ...options, staleTime: 5_000 })
  const courseId = queryClient.getQueryData(options.queryKey)?.lesson.courseId
  if (courseId) await queryClient.prefetchQuery(outlineQuery(courseId))
}

export function useSaveLesson({ id, courseId }: AuthoringLesson) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async ({
      patch,
      etag,
    }: {
      patch: LessonPatch
      etag: string
    }): Promise<LoadedLesson> => {
      const { data, error, response } = await api.PATCH('/lessons/{lessonId}', {
        params: { path: { lessonId: id }, header: { 'If-Match': etag } },
        body: patch,
      })
      if (!data) throw toApiError(response, error)
      return loaded(data, response)
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: outlineQuery(courseId).queryKey })
      refreshContent(queryClient)
    },
  })
}

export type LessonImage = components['schemas']['LessonImage']

/** An image for the text of the lesson; the file itself is the body, like a cover. */
export async function uploadLessonImage(lessonId: string, file: File): Promise<LessonImage> {
  const { data, error, response } = await api.POST('/lessons/{lessonId}/images', {
    params: { path: { lessonId } },
    // The generated type for binary is string.
    body: file as unknown as string,
    bodySerializer: (body) => body,
    headers: { 'Content-Type': file.type },
  })
  if (!data) throw toApiError(response, error)
  return data
}
