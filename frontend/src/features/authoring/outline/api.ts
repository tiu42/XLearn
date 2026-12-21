import { queryOptions, useMutation, useQueryClient, type QueryClient } from '@tanstack/react-query'

import { courseSummaryQuery } from '@/features/learners/api'
import { api } from '@/lib/api'
import type { components } from '@/lib/api-client/client'
import { ApiError, toApiError } from '@/lib/problem'

import { refreshLists } from '../api'
import { arrange, type Order } from './order'

export type Outline = components['schemas']['AuthoringOutline']
export type OutlineModule = components['schemas']['AuthoringModule']
export type OutlineLesson = components['schemas']['AuthoringOutlineLesson']
export type ArchivedLesson = components['schemas']['ArchivedLesson']
export type LessonType = components['schemas']['LessonType']

const outlineKey = (courseId: string) => ['authoring', 'outline', courseId]

export const outlineQuery = (courseId: string) =>
  queryOptions({
    queryKey: outlineKey(courseId),
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/authoring/courses/{courseId}/outline', {
        params: { path: { courseId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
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

export type OutlineChange =
  | { kind: 'addModule'; title: string }
  | { kind: 'renameModule'; moduleId: string; title: string }
  | { kind: 'deleteModule'; moduleId: string }
  | { kind: 'addLesson'; moduleId: string; title: string; type: LessonType }
  | { kind: 'deleteLesson'; lessonId: string }
  | { kind: 'restoreLesson'; lessonId: string }

/** Each answers with the whole outline. */
function send(courseId: string, change: Exclude<OutlineChange, { kind: 'addLesson' }>) {
  switch (change.kind) {
    case 'addModule':
      return api.POST('/courses/{courseId}/modules', {
        params: { path: { courseId } },
        body: { title: change.title },
      })
    case 'renameModule':
      return api.PATCH('/modules/{moduleId}', {
        params: { path: { moduleId: change.moduleId } },
        body: { title: change.title },
      })
    case 'deleteModule':
      return api.DELETE('/modules/{moduleId}', {
        params: { path: { moduleId: change.moduleId } },
      })
    case 'deleteLesson':
      return api.DELETE('/lessons/{lessonId}', {
        params: { path: { lessonId: change.lessonId } },
      })
    case 'restoreLesson':
      return api.POST('/lessons/{lessonId}/restore', {
        params: { path: { lessonId: change.lessonId } },
      })
  }
}

/** Every change but the order. Resolves once the new outline is there. */
export function useChangeOutline(courseId: string) {
  const queryClient = useQueryClient()
  const queryKey = outlineKey(courseId)
  return useMutation({
    mutationFn: async (change: OutlineChange) => {
      if (change.kind === 'addLesson') {
        const { data, error, response } = await api.POST('/modules/{moduleId}/lessons', {
          params: { path: { moduleId: change.moduleId } },
          body: { title: change.title, type: change.type },
        })
        if (!data) throw toApiError(response, error)
        await queryClient.invalidateQueries({ queryKey })
        return
      }
      const { data, error, response } = await send(courseId, change)
      if (!data) throw toApiError(response, error)
      await queryClient.cancelQueries({ queryKey })
      queryClient.setQueryData<Outline>(queryKey, data)
    },
    onSuccess: () => refreshContent(queryClient),
    // What it names may be gone: the page was then out of date.
    onError: () => void queryClient.invalidateQueries({ queryKey }),
  })
}

/** Shown in the new order at once; put back when refused. */
export function useReorder(courseId: string) {
  const queryClient = useQueryClient()
  const queryKey = outlineKey(courseId)
  return useMutation({
    // One after the other: each says where everything goes.
    scope: { id: `outline-${courseId}` },
    mutationFn: async (order: Order) => {
      const { data, error, response } = await api.PUT('/courses/{courseId}/outline', {
        params: { path: { courseId } },
        body: { modules: order },
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    onMutate: async (order) => {
      const before = queryClient.getQueryData<Outline>(queryKey)
      if (before) queryClient.setQueryData<Outline>(queryKey, arrange(before, order))
      await queryClient.cancelQueries({ queryKey })
      return { before }
    },
    onSuccess: () => refreshContent(queryClient),
    onError: (_error, _order, context) => {
      if (context?.before) queryClient.setQueryData(queryKey, context.before)
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey }),
  })
}
