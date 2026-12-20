import { z } from 'zod'

import { optionalParam, textParam } from '@/lib/search-params'

import type { CertificateState } from './api'

/** /certificates?state=&q= */
export type CertificatesSearch = {
  state?: CertificateState
  q?: string
}

const state = optionalParam(z.enum(['ACTIVE', 'EXPIRING', 'EXPIRED']))

export function parseCertificatesSearch(search: Record<string, unknown>): CertificatesSearch {
  return { state: state(search.state), q: textParam(search.q) }
}
