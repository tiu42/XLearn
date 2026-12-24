import { queryOptions } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { components } from '@/lib/api-client/client'
import { toApiError } from '@/lib/problem'

export type LearnerHome = components['schemas']['LearnerHome']
export type HomeExam = components['schemas']['HomeExam']
export type TeachingHome = components['schemas']['TeachingHome']
export type TeachingTask = components['schemas']['TeachingTask']
export type AdminOverview = components['schemas']['AdminOverview']

// A home page tells what is left to do, so it is asked again on every visit; what was there
// stays on screen meanwhile.
const FRESH = { staleTime: 0 }

export const learnerHomeQuery = queryOptions({
  queryKey: ['me', 'home'],
  queryFn: async ({ signal }) => {
    const { data, error, response } = await api.GET('/me/home', { signal })
    if (!data) throw toApiError(response, error)
    return data
  },
  ...FRESH,
})

export const teachingHomeQuery = queryOptions({
  queryKey: ['teaching', 'home'],
  queryFn: async ({ signal }) => {
    const { data, error, response } = await api.GET('/teaching/home', { signal })
    if (!data) throw toApiError(response, error)
    return data
  },
  ...FRESH,
})

export const adminOverviewQuery = queryOptions({
  queryKey: ['admin', 'overview'],
  queryFn: async ({ signal }) => {
    const { data, error, response } = await api.GET('/admin/overview', { signal })
    if (!data) throw toApiError(response, error)
    return data
  },
  ...FRESH,
})
