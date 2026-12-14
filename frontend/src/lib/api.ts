/**
 * The API client every feature uses (10.2 lib/api.ts): adds the Bearer token, and on a
 * 401 refreshes the access token once (shared by concurrent requests) and retries.
 */
import type { Middleware } from 'openapi-fetch'

import { API_BASE_URL, createApiClient, type components } from '@/lib/api-client/client'
import { endSession, getAccessToken, setAccessToken } from '@/lib/session'

type TokenResponse = components['schemas']['TokenResponse']

let refreshing: Promise<string | null> | null = null

/** New access token from the refresh cookie; null when the session is over. */
export function refreshAccessToken(): Promise<string | null> {
  refreshing ??= (async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/auth/refresh`, {
        method: 'POST',
        credentials: 'same-origin',
      })
      if (!res.ok) return null
      const body = (await res.json()) as TokenResponse
      setAccessToken(body.accessToken)
      return body.accessToken
    } catch {
      return null
    } finally {
      refreshing = null
    }
  })()
  return refreshing
}

const pending = new Map<string, Request>()

const authMiddleware: Middleware = {
  onRequest({ request, id }) {
    const token = getAccessToken()
    if (token) request.headers.set('Authorization', `Bearer ${token}`)
    // Keep a copy to replay after a refresh (the body can only be read once).
    pending.set(id, request.clone())
    return request
  },
  async onResponse({ request, response, id }) {
    const original = pending.get(id)
    pending.delete(id)
    const isAuthCall = new URL(request.url).pathname.startsWith(`${API_BASE_URL}/auth/`)
    if (response.status !== 401 || isAuthCall || !original) return response

    const token = await refreshAccessToken()
    if (!token) {
      endSession()
      return response
    }
    const retry = new Request(original)
    retry.headers.set('Authorization', `Bearer ${token}`)
    return fetch(retry)
  },
  onError({ id }) {
    pending.delete(id)
  },
}

export const api = createApiClient()
api.use(authMiddleware)
