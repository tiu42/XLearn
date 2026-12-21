import { queryOptions, useMutation, useQueryClient } from '@tanstack/react-query'

import { outlineQuery, refreshContent } from '@/features/authoring/outline/api'
import { api } from '@/lib/api'
import type { components } from '@/lib/api-client/client'
import { toApiError } from '@/lib/problem'

import type { AuthoringLesson } from '../api'

export type LessonSlides = components['schemas']['LessonSlides']
export type SlideDeck = components['schemas']['AuthoringSlideDeck']

const POLL_MS = 2_000

/** Followed while the server works on the file, then left alone: the addresses of the images
 *  change with every reading. */
export const slidesQuery = (lessonId: string) =>
  queryOptions({
    queryKey: ['authoring', 'slides', lessonId],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/authoring/lessons/{lessonId}/slides', {
        params: { path: { lessonId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    staleTime: 60_000,
    refetchInterval: (query) =>
      query.state.data?.deck?.source?.status === 'PROCESSING' ? POLL_MS : false,
    refetchOnWindowFocus: false,
  })

/** Gives the lesson the file just uploaded, or (null) drops the one waiting for publishing. */
export function useSetSlides({ id, courseId }: Pick<AuthoringLesson, 'id' | 'courseId'>) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (mediaId: string | null) => {
      const params = { path: { lessonId: id } }
      const { data, error, response } = mediaId
        ? await api.PUT('/lessons/{lessonId}/slides', { params, body: { mediaId } })
        : await api.DELETE('/lessons/{lessonId}/slides', { params })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: (slides) => {
      queryClient.setQueryData(slidesQuery(id).queryKey, slides)
      void queryClient.invalidateQueries({ queryKey: outlineQuery(courseId).queryKey })
      refreshContent(queryClient)
    },
  })
}
