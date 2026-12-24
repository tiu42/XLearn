import {
  keepPreviousData,
  queryOptions,
  useMutation,
  useQueryClient,
} from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { components, paths } from '@/lib/api-client/client'
import { ApiError, toApiError } from '@/lib/problem'

import type { UsersSearch } from './search'

export type AdminUserRow = components['schemas']['AdminUserRow']
export type AdminUser = components['schemas']['AdminUser']
export type StoredRole = components['schemas']['StoredRole']
export type UserCreate = components['schemas']['UserCreate']
export type UserUpdate = components['schemas']['UserUpdate']
export type JobTitle = components['schemas']['JobTitle']
export type UserImportRow = components['schemas']['UserImportRow']
export type UserImportPreview = components['schemas']['UserImportPreview']
export type ImportCounts = components['schemas']['ImportCounts']
export type ImportAction = components['schemas']['ImportAction']
type UsersParams = NonNullable<paths['/users']['get']['parameters']['query']>

export const USERS_PAGE_SIZE = 20

export const ROLE_LABELS: Record<StoredRole, string> = {
  INSTRUCTOR: 'Instructor',
  TRAINING_MANAGER: 'Quản lý đào tạo',
  ADMIN: 'Admin',
}

export const usersParams = (search: UsersSearch, cursor?: string): UsersParams => ({
  q: search.q,
  departmentId: search.department,
  jobTitleId: search.jobTitle,
  role: search.role,
  status: search.status,
  missing: search.missing,
  limit: USERS_PAGE_SIZE,
  cursor,
})

export const usersQuery = (params: UsersParams) =>
  queryOptions({
    queryKey: ['admin', 'users', params],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/users', {
        params: { query: params },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    placeholderData: keepPreviousData,
  })

export const userQuery = (userId: string) =>
  queryOptions({
    queryKey: ['admin', 'user', userId],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/users/{userId}', {
        params: { path: { userId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    retry: (failures, error) =>
      failures < 1 && !(error instanceof ApiError && error.status < 500),
  })

export const jobTitlesQuery = queryOptions({
  queryKey: ['job-titles'],
  queryFn: async () => {
    const { data, error, response } = await api.GET('/job-titles', {
      params: { query: { includeInactive: true } },
    })
    if (!data) throw toApiError(response, error)
    return data
  },
  staleTime: 5 * 60_000,
})

/** After a change: the lists and this user afresh. */
function useRefresh() {
  const queryClient = useQueryClient()
  return (user?: AdminUser) => {
    if (user) queryClient.setQueryData(userQuery(user.id).queryKey, user)
    void queryClient.invalidateQueries({ queryKey: ['admin', 'users'] })
    void queryClient.invalidateQueries({ queryKey: ['departments'] })
    void queryClient.invalidateQueries({ queryKey: ['job-titles'] })
  }
}

export function useCreateUser() {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async (body: UserCreate) => {
      const { data, error, response } = await api.POST('/users', { body })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: refresh,
  })
}

/** Saves the profile, then the roles when they changed: one button on the page. */
export function useSaveUser(userId: string) {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async ({ profile, roles }: { profile: UserUpdate; roles?: StoredRole[] }) => {
      const saved = await api.PATCH('/users/{userId}', {
        params: { path: { userId } },
        body: profile,
      })
      if (!saved.data) throw toApiError(saved.response, saved.error)
      if (!roles) return saved.data
      const { data, error, response } = await api.PUT('/users/{userId}/roles', {
        params: { path: { userId } },
        body: { roles },
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: refresh,
  })
}

export function useDisableUser(userId: string) {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async (reason: string) => {
      const { data, error, response } = await api.POST('/users/{userId}/disable', {
        params: { path: { userId } },
        body: { reason },
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: refresh,
  })
}

export function useEnableUser(userId: string) {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async () => {
      const { data, error, response } = await api.POST('/users/{userId}/enable', {
        params: { path: { userId } },
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: refresh,
  })
}

export function useResetPassword(userId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (password: string) => {
      const { error, response } = await api.POST('/users/{userId}/password-reset', {
        params: { path: { userId } },
        body: { password },
      })
      if (!response.ok) throw toApiError(response, error)
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: userQuery(userId).queryKey }),
  })
}

export function usePreviewImport() {
  return useMutation({
    mutationFn: async (body: { fileName: string; rows: UserImportRow[] }) => {
      const { data, error, response } = await api.POST('/user-imports/preview', { body })
      if (!data) throw toApiError(response, error)
      return data
    },
  })
}

export function useApplyImport() {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async (body: { fileName: string; rows: UserImportRow[] }) => {
      const { data, error, response } = await api.POST('/user-imports', { body })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: () => refresh(),
  })
}
