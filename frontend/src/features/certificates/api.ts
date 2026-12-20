import { keepPreviousData, queryOptions } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { components, paths } from '@/lib/api-client/client'
import { toApiError } from '@/lib/problem'

export type MyCertificateRow = components['schemas']['MyCertificateRow']
export type CertificateState = components['schemas']['CertificateState']
export type MyCertificatesParams = NonNullable<
  paths['/me/certificates']['get']['parameters']['query']
>

export const myCertificatesQuery = (params: MyCertificatesParams) =>
  queryOptions({
    queryKey: ['me', 'certificates', params],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/me/certificates', {
        params: { query: params },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    placeholderData: keepPreviousData,
  })
