/**
 * Access token, kept in memory only (never localStorage): a page reload restores it
 * through POST /auth/refresh and the HttpOnly refresh cookie (8.2).
 */

type Listener = () => void

let accessToken: string | null = null
const endedListeners = new Set<Listener>()

export function getAccessToken(): string | null {
  return accessToken
}

export function setAccessToken(token: string | null): void {
  accessToken = token
}

/** The session died (refresh refused): the app should send the user to /login. */
export function endSession(): void {
  const hadSession = accessToken !== null
  accessToken = null
  if (hadSession) endedListeners.forEach((listener) => listener())
}

export function onSessionEnded(listener: Listener): () => void {
  endedListeners.add(listener)
  return () => endedListeners.delete(listener)
}
