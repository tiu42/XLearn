import { queryOptions, useMutation, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { components } from '@/lib/api-client/client'
import { toApiError } from '@/lib/problem'

export type CertificateSettings = components['schemas']['CertificateSettings']
export type CertificateSettingsInput = components['schemas']['CertificateSettingsInput']
export type CertificateImage = components['schemas']['CertificateImage']

export const certificateSettingsQuery = queryOptions({
  queryKey: ['certificate-settings'],
  queryFn: async ({ signal }) => {
    const { data, error, response } = await api.GET('/certificate-settings', { signal })
    if (!data) throw toApiError(response, error)
    return data
  },
})

export async function uploadCertificateImage(file: File): Promise<CertificateImage> {
  const { data, error, response } = await api.POST('/certificate-images', {
    // The file itself is the body; the generated type for binary is string.
    body: file as unknown as string,
    bodySerializer: (body) => body,
    headers: { 'Content-Type': file.type },
  })
  if (!data) throw toApiError(response, error)
  return data
}

export function useSaveCertificateSettings() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (body: CertificateSettingsInput) => {
      const { data, error, response } = await api.PUT('/certificate-settings', { body })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: (data) => queryClient.setQueryData(certificateSettingsQuery.queryKey, data),
  })
}
