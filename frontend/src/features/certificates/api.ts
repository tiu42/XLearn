import { keepPreviousData, queryOptions } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { components, paths } from '@/lib/api-client/client'
import { ApiError, toApiError } from '@/lib/problem'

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

export type CertificateDetail = components['schemas']['CertificateDetail']
export type CertificateLayout = components['schemas']['CertificateLayoutView']
export type CertificateVerification = components['schemas']['CertificateVerification']

export const certificateQuery = (certificateId: string) =>
  queryOptions({
    queryKey: ['certificates', certificateId],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/certificates/{certificateId}', {
        params: { path: { certificateId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
  })

/** ``code`` already normalized: 16 characters A–Z 0–9. */
export const verificationQuery = (code: string) =>
  queryOptions({
    queryKey: ['certificate-verifications', code],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/certificate-verifications/{code}', {
        params: { path: { code } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    // A code that matches nothing stays unknown: no point asking again.
    retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 2,
  })

/** "chung-chi-….pdf" from Content-Disposition. */
function fileName(response: Response): string {
  const header = response.headers.get('Content-Disposition') ?? ''
  return /filename="([^"]+)"/.exec(header)?.[1] ?? 'chung-chi.pdf'
}

/**
 * UC-14 step 3. Through the API client, which adds the Bearer token (a plain link could not),
 * then saved by the browser.
 */
export async function downloadCertificatePdf(certificateId: string): Promise<void> {
  const { data, error, response } = await api.GET('/certificates/{certificateId}/pdf', {
    params: { path: { certificateId } },
    parseAs: 'blob',
  })
  if (!data) throw toApiError(response, error)
  const url = URL.createObjectURL(data)
  try {
    const link = document.createElement('a')
    link.href = url
    link.download = fileName(response)
    document.body.append(link)
    link.click()
    link.remove()
  } finally {
    // After the click has started the download.
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
}
