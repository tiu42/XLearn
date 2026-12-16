import {
  keepPreviousData,
  queryOptions,
  useMutation,
  useQueryClient,
} from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { components, paths } from '@/lib/api-client/client'
import { ApiError, toApiError } from '@/lib/problem'

export type CourseCard = components['schemas']['CourseCard']
export type CourseDetail = components['schemas']['CourseDetail']
export type LessonOutline = components['schemas']['LessonOutline']
export type ModuleOutline = components['schemas']['ModuleOutline']
export type Category = components['schemas']['Category']
export type CatalogParams = NonNullable<
  paths['/catalog/courses']['get']['parameters']['query']
>

export const categoriesQuery = queryOptions({
  queryKey: ['categories'],
  queryFn: async () => {
    const { data, error, response } = await api.GET('/categories')
    if (!data) throw toApiError(response, error)
    return data
  },
  staleTime: 5 * 60_000,
})

export const catalogQuery = (params: CatalogParams) =>
  queryOptions({
    queryKey: ['catalog', params],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/catalog/courses', {
        params: { query: params },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    placeholderData: keepPreviousData,
  })

export const courseDetailQuery = (slug: string) =>
  queryOptions({
    queryKey: ['course', slug],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/course-slugs/{slug}', {
        params: { path: { slug } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    // "Not found" is an answer, not a failure to retry.
    retry: (failures, error) =>
      failures < 1 && !(error instanceof ApiError && error.status < 500),
  })

/** UC-04. Refreshes the page also when refused: the course or the enrollment has changed. */
export function useEnroll(course: Pick<CourseDetail, 'id' | 'slug'>) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async () => {
      const { data, error, response } = await api.POST('/courses/{courseId}/enrollments', {
        params: { path: { courseId: course.id } },
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ['course', course.slug] }),
        queryClient.invalidateQueries({ queryKey: ['catalog'] }),
        queryClient.invalidateQueries({ queryKey: ['me', 'enrollments'] }),
      ]),
  })
}
