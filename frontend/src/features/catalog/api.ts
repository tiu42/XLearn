import { keepPreviousData, queryOptions } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { components, paths } from '@/lib/api-client/client'
import { toApiError } from '@/lib/problem'

export type CourseCard = components['schemas']['CourseCard']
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
