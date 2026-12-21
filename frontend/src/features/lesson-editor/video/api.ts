import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { outlineQuery, refreshContent } from '@/features/authoring/outline/api'
import { api } from '@/lib/api'
import type { components } from '@/lib/api-client/client'
import { toApiError } from '@/lib/problem'

import type { AuthoringLesson } from '../api'

export type MediaAsset = components['schemas']['MediaAsset']

const POLL_MS = 2_000

/** The video as it is now: followed while the server works on it, then left alone (its address
 *  changes with every reading, which would restart the player). */
export function useMedia(asset: MediaAsset) {
  return useQuery({
    queryKey: ['authoring', 'media', asset.id],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/media/{mediaId}', {
        params: { path: { mediaId: asset.id } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    initialData: asset,
    staleTime: Infinity,
    gcTime: 0,
    refetchInterval: (query) => (query.state.data?.status === 'PROCESSING' ? POLL_MS : false),
    refetchOnReconnect: false,
  })
}

/** Gives the lesson the video just uploaded, or (null) drops the one waiting for publishing. */
export function useSetVideo({ id, courseId }: AuthoringLesson) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (mediaId: string | null) => {
      const params = { path: { lessonId: id } }
      const { data, error, response } = mediaId
        ? await api.PUT('/lessons/{lessonId}/video', { params, body: { mediaId } })
        : await api.DELETE('/lessons/{lessonId}/video', { params })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: outlineQuery(courseId).queryKey })
      refreshContent(queryClient)
    },
  })
}
