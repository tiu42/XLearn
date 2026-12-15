import createClient from 'openapi-fetch'

import type { paths } from './schema.generated'

/** The web app knows one base URL (9.3, Q-29). */
export const API_BASE_URL = '/api/v1'

export function createApiClient() {
  return createClient<paths>({ baseUrl: API_BASE_URL, credentials: 'same-origin' })
}

export type { components, paths } from './schema.generated'
