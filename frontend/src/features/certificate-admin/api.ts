import { keepPreviousData, queryOptions, useMutation, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { components, paths } from '@/lib/api-client/client'
import { toApiError } from '@/lib/problem'

export type AdminCertificateRow = components['schemas']['AdminCertificateRow']
export type AdminCertificateState = AdminCertificateRow['state']
export type AdminCertificatesParams = NonNullable<
  paths['/certificates']['get']['parameters']['query']
>

export const ADMIN_CERTIFICATES_PAGE_SIZE = 20

export const adminCertificatesQuery = (params: AdminCertificatesParams) =>
  queryOptions({
    queryKey: ['admin', 'certificates', params],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/certificates', {
        params: { query: params },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    placeholderData: keepPreviousData,
  })

/** Everything that shows a certificate is read again: lists, the detail, learner reports. */
function useRefresh() {
  const queryClient = useQueryClient()
  return () => {
    for (const queryKey of [['admin', 'certificates'], ['certificates'], ['reports'], ['me']]) {
      void queryClient.invalidateQueries({ queryKey })
    }
  }
}

export function useRevokeCertificate() {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async ({ id, reason }: { id: string; reason: string }) => {
      const { error, response } = await api.POST('/certificates/{certificateId}/revoke', {
        params: { path: { certificateId: id } },
        body: { reason },
      })
      if (!response.ok) throw toApiError(response, error)
    },
    onSuccess: refresh,
  })
}

export function useRenewCertificate() {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async ({ id, expiresAt }: { id: string; expiresAt: string | null }) => {
      const { error, response } = await api.POST('/certificates/{certificateId}/renew', {
        params: { path: { certificateId: id } },
        body: { expiresAt },
      })
      if (!response.ok) throw toApiError(response, error)
    },
    onSuccess: refresh,
  })
}
