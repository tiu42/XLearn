import { z } from 'zod'

import { optionalParam, textParam } from '@/lib/search-params'

import type { AdminCertificateState } from './api'

/** /admin/certificates?q=&state= */
export type AdminCertificatesSearch = {
  q?: string
  state?: AdminCertificateState
}

const state = optionalParam(z.enum(['ACTIVE', 'EXPIRING', 'EXPIRED', 'REVOKED']))

export function parseAdminCertificatesSearch(
  search: Record<string, unknown>,
): AdminCertificatesSearch {
  return { q: textParam(search.q), state: state(search.state) }
}
