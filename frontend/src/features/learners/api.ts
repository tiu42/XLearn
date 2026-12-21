import {
  keepPreviousData,
  queryOptions,
  useMutation,
  useQueryClient,
  type QueryClient,
} from '@tanstack/react-query'

import { refreshLists } from '@/features/authoring/api'
import { api } from '@/lib/api'
import type { components, paths } from '@/lib/api-client/client'
import { ApiError, toApiError } from '@/lib/problem'

import type { LearnersSearch } from './search'

export type CourseLearner = components['schemas']['CourseLearner']
export type CourseLearnersPage = components['schemas']['CourseLearnersPage']
export type LearnerState = components['schemas']['LearnerState']
export type AssignableUser = components['schemas']['AssignableUser']
export type AssignInput = components['schemas']['AssignLearnersInput']
export type AssignResult = components['schemas']['AssignLearnersResult']
export type LearnersParams = NonNullable<
  paths['/courses/{courseId}/learners']['get']['parameters']['query']
>

/** The course above the list. Not the query of the edit form, which must be read afresh. */
export const courseSummaryQuery = (courseId: string) =>
  queryOptions({
    queryKey: ['authoring', 'course-summary', courseId],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/authoring/courses/{courseId}', {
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

export const LEARNERS_PAGE_SIZE = 10

export const learnersParams = (search: LearnersSearch, cursor?: string): LearnersParams => ({
  q: search.q,
  state: search.state,
  departmentId: search.department,
  type: search.type,
  limit: LEARNERS_PAGE_SIZE,
  cursor,
})

/** What the page opens with. Never throws: the page shows what failed. */
export async function loadLearners(
  queryClient: QueryClient,
  courseId: string,
  search: LearnersSearch,
) {
  await Promise.all([
    queryClient.prefetchQuery(courseSummaryQuery(courseId)),
    queryClient.prefetchQuery(courseLearnersQuery(courseId, learnersParams(search))),
  ])
}

export const courseLearnersQuery = (courseId: string, params: LearnersParams) =>
  queryOptions({
    queryKey: ['authoring', 'learners', courseId, params],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/courses/{courseId}/learners', {
        params: { path: { courseId }, query: params },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    placeholderData: keepPreviousData,
  })

/** The first matches only: the company has thousands of people. */
export const ASSIGNABLE_LIMIT = 20

export const assignableUsersQuery = (courseId: string, q: string) =>
  queryOptions({
    queryKey: ['authoring', 'learners', courseId, 'assignable', q],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/courses/{courseId}/assignable-users', {
        params: { path: { courseId }, query: { q, limit: ASSIGNABLE_LIMIT } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    enabled: q !== '',
    placeholderData: keepPreviousData,
  })

/** What assigning these people would do now. */
export const assignmentPreviewQuery = (courseId: string, input: AssignInput) =>
  queryOptions({
    queryKey: ['authoring', 'learners', courseId, 'assignment-preview', input],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.POST('/courses/{courseId}/assignments/preview', {
        params: { path: { courseId } },
        body: input,
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    placeholderData: keepPreviousData,
    gcTime: 0,
  })

/** After any change: the learners, and the numbers shown elsewhere. */
function useRefresh(courseId: string) {
  const queryClient = useQueryClient()
  return () => {
    void queryClient.invalidateQueries({ queryKey: ['authoring', 'learners', courseId] })
    refreshLists(queryClient)
  }
}

export function useAssignLearners(courseId: string) {
  return useMutation({
    mutationFn: async (input: AssignInput): Promise<AssignResult> => {
      const { data, error, response } = await api.POST('/courses/{courseId}/assignments', {
        params: { path: { courseId } },
        body: input,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: useRefresh(courseId),
  })
}

export function useSetDueDate(courseId: string, enrollmentId: string) {
  return useMutation({
    mutationFn: async (dueDate: string | null) => {
      const { data, error, response } = await api.PATCH('/enrollments/{enrollmentId}', {
        params: { path: { enrollmentId } },
        body: { dueDate },
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    // Also when refused: the list was then out of date.
    onSettled: useRefresh(courseId),
  })
}

export function useRemoveLearner(courseId: string, enrollmentId: string) {
  return useMutation({
    mutationFn: async (reason: string) => {
      const { data, error, response } = await api.POST('/enrollments/{enrollmentId}/remove', {
        params: { path: { enrollmentId } },
        body: { reason },
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSettled: useRefresh(courseId),
  })
}
