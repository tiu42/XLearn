import {
  infiniteQueryOptions,
  queryOptions,
  useMutation,
  useQueryClient,
} from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { components } from '@/lib/api-client/client'
import { toApiError } from '@/lib/problem'

export type Notification = components['schemas']['Notification']
export type CourseMessageInput = components['schemas']['CourseMessageInput']

/** Each space lists, counts and marks as read only what concerns it. */
export type NotificationSpace = 'LEARN' | 'TEACH'

const PAGE_SIZE = 20

async function fetchPage(
  space: NotificationSpace,
  cursor: string | undefined,
  limit: number,
  signal: AbortSignal,
) {
  const { data, error, response } = await api.GET('/me/notifications', {
    params: { query: { space, cursor, limit } },
    signal,
  })
  if (!data) throw toApiError(response, error)
  return data
}

/** The list of the page, newest first; "Xem thông báo cũ hơn" fetches the next page. */
export const notificationsQuery = (space: NotificationSpace) =>
  infiniteQueryOptions({
    queryKey: ['me', 'notifications', 'list', space],
    queryFn: ({ pageParam, signal }) => fetchPage(space, pageParam, PAGE_SIZE, signal),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.page.nextCursor ?? undefined,
  })

/** The sidebar badge: asked again every minute and when the tab comes back. */
export const unreadCountQuery = (space: NotificationSpace) =>
  queryOptions({
    queryKey: ['me', 'notifications', 'unread', space],
    queryFn: async ({ signal }) => (await fetchPage(space, undefined, 1, signal)).unreadCount,
    refetchInterval: 60_000,
    refetchOnWindowFocus: true,
  })

function useRefresh() {
  const client = useQueryClient()
  return () => client.invalidateQueries({ queryKey: ['me', 'notifications'] })
}

export function useMarkRead() {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async (notificationId: string) => {
      const { error, response } = await api.POST('/me/notifications/{notificationId}/read', {
        params: { path: { notificationId } },
      })
      if (!response.ok) throw toApiError(response, error)
    },
    onSettled: refresh,
  })
}

export function useMarkAllRead(space: NotificationSpace) {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async () => {
      const { error, response } = await api.POST('/me/notifications/read-all', {
        params: { query: { space } },
      })
      if (!response.ok) throw toApiError(response, error)
    },
    onSettled: refresh,
  })
}

export function useSendCourseNotification(courseId: string) {
  return useMutation({
    mutationFn: async (body: CourseMessageInput) => {
      const { data, error, response } = await api.POST('/courses/{courseId}/notifications', {
        params: { path: { courseId } },
        body,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
  })
}
