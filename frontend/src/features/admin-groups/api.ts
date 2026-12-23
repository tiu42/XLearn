import {
  keepPreviousData,
  queryOptions,
  useMutation,
  useQueryClient,
} from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { components } from '@/lib/api-client/client'
import { ApiError, toApiError } from '@/lib/problem'

export type UserGroupRow = components['schemas']['UserGroupRow']
export type UserGroupDetail = components['schemas']['UserGroupDetail']
export type UserGroupType = components['schemas']['UserGroupType']
export type GroupCriteria = components['schemas']['GroupCriteria']
export type GroupMembersResult = components['schemas']['GroupMembersResult']

export const MEMBERS_PAGE_SIZE = 20

export const groupsQuery = (params: { q?: string; type?: UserGroupType } = {}) =>
  queryOptions({
    queryKey: ['user-groups', params],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/user-groups', {
        params: { query: params },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    placeholderData: keepPreviousData,
  })

export const groupQuery = (groupId: string) =>
  queryOptions({
    queryKey: ['user-group', groupId],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/user-groups/{groupId}', {
        params: { path: { groupId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    retry: (failures, error) =>
      failures < 1 && !(error instanceof ApiError && error.status < 500),
  })

export const membersQuery = (groupId: string, q: string | undefined, cursor?: string) =>
  queryOptions({
    queryKey: ['user-group', groupId, 'members', q, cursor],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/user-groups/{groupId}/members', {
        params: { path: { groupId }, query: { q, cursor, limit: MEMBERS_PAGE_SIZE } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    placeholderData: keepPreviousData,
  })

function useRefresh() {
  const queryClient = useQueryClient()
  return () => {
    void queryClient.invalidateQueries({ queryKey: ['user-groups'] })
    void queryClient.invalidateQueries({ queryKey: ['user-group'] })
  }
}

export function useCreateGroup() {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async (body: components['schemas']['UserGroupCreate']) => {
      const { data, error, response } = await api.POST('/user-groups', { body })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: refresh,
  })
}

export function useUpdateGroup(groupId: string) {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async (body: components['schemas']['UserGroupUpdate']) => {
      const { data, error, response } = await api.PATCH('/user-groups/{groupId}', {
        params: { path: { groupId } },
        body,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: refresh,
  })
}

export function useDeleteGroup(groupId: string) {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async () => {
      const { error, response } = await api.DELETE('/user-groups/{groupId}', {
        params: { path: { groupId } },
      })
      if (!response.ok) throw toApiError(response, error)
    },
    onSuccess: refresh,
  })
}

export function useChangeMembers(groupId: string) {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async (body: { add?: string[]; remove?: string[] }) => {
      const { data, error, response } = await api.POST('/user-groups/{groupId}/members', {
        params: { path: { groupId } },
        body,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: refresh,
  })
}
