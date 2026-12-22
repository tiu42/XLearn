import { queryOptions, type QueryClient } from '@tanstack/react-query'

import { api, refreshAccessToken } from '@/lib/api'
import type { components } from '@/lib/api-client/client'
import { toApiError } from '@/lib/problem'
import { endSession, getAccessToken, setAccessToken } from '@/lib/session'

export type Me = components['schemas']['Me']
export type Role = components['schemas']['Role']
export type LoginInput = components['schemas']['LoginRequest']
export type PasswordChangeInput = components['schemas']['PasswordChange']

export async function login(input: LoginInput) {
  const { data, error, response } = await api.POST('/auth/login', { body: input })
  if (!data) throw toApiError(response, error)
  setAccessToken(data.accessToken)
  return data
}

export async function logout(): Promise<void> {
  try {
    await api.POST('/auth/logout')
  } finally {
    setAccessToken(null)
  }
}

export async function changePassword(input: PasswordChangeInput): Promise<void> {
  const { data, error, response } = await api.POST('/me/password', { body: input })
  if (!data) throw toApiError(response, error)
  setAccessToken(data.accessToken)
}

async function fetchMe(): Promise<Me> {
  const { data, error, response } = await api.GET('/me')
  if (!data) throw toApiError(response, error)
  return data
}

export const meQuery = queryOptions({
  queryKey: ['me'],
  queryFn: fetchMe,
  staleTime: 5 * 60_000,
})

/**
 * The signed-in user, or null. Restores the access token from the refresh cookie
 * after a page reload. Called by the root route before every navigation; the result
 * is cached by TanStack Query, so it only hits the API when needed.
 */
export async function loadSession(queryClient: QueryClient): Promise<Me | null> {
  if (!getAccessToken() && !(await refreshAccessToken())) {
    queryClient.removeQueries({ queryKey: meQuery.queryKey })
    return null
  }
  try {
    return await queryClient.ensureQueryData(meQuery)
  } catch {
    endSession()
    queryClient.removeQueries({ queryKey: meQuery.queryKey })
    return null
  }
}

/** A training manager also holds the Instructor's rights (22/12/2026). */
export function hasRole(me: Me, role: Role): boolean {
  if (role === 'INSTRUCTOR' && me.roles.includes('TRAINING_MANAGER')) return true
  return me.roles.includes(role)
}

/** Creates courses and exams and sees every course: a training manager, or an admin. */
export function isTrainingManager(me: Me): boolean {
  return me.roles.includes('TRAINING_MANAGER') || me.roles.includes('ADMIN')
}

/**
 * Landing page after login (UC-01 5, 5a): Admin → /admin, Instructor and training manager →
 * /teach, else /.
 */
export function homePathFor(me: Me): '/' | '/teach' | '/admin' {
  if (hasRole(me, 'ADMIN')) return '/admin'
  if (hasRole(me, 'INSTRUCTOR')) return '/teach'
  return '/'
}
