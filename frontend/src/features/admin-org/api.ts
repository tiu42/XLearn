import { useMutation, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { components } from '@/lib/api-client/client'
import { toApiError } from '@/lib/problem'

export type Department = components['schemas']['Department']
export type DepartmentUpdate = components['schemas']['DepartmentUpdate']
export type JobTitle = components['schemas']['JobTitle']
export type JobTitleUpdate = components['schemas']['JobTitleUpdate']

function useRefresh() {
  const queryClient = useQueryClient()
  return () => {
    void queryClient.invalidateQueries({ queryKey: ['departments'] })
    void queryClient.invalidateQueries({ queryKey: ['job-titles'] })
    void queryClient.invalidateQueries({ queryKey: ['admin', 'users'] })
  }
}

export function useSaveDepartment(departmentId: string | null) {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async (body: DepartmentUpdate & { code: string; name: string }) => {
      const { data, error, response } = departmentId
        ? await api.PATCH('/departments/{departmentId}', {
            params: { path: { departmentId } },
            body,
          })
        : await api.POST('/departments', { body })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: refresh,
  })
}

export function useSetDepartmentActive(departmentId: string) {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async (isActive: boolean) => {
      const { data, error, response } = await api.PATCH('/departments/{departmentId}', {
        params: { path: { departmentId } },
        body: { isActive },
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: refresh,
  })
}

export function useSaveJobTitle(jobTitleId: string | null) {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async (body: JobTitleUpdate & { code: string; name: string }) => {
      const { data, error, response } = jobTitleId
        ? await api.PATCH('/job-titles/{jobTitleId}', { params: { path: { jobTitleId } }, body })
        : await api.POST('/job-titles', { body })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: refresh,
  })
}

export function useSetJobTitleActive(jobTitleId: string) {
  const refresh = useRefresh()
  return useMutation({
    mutationFn: async (isActive: boolean) => {
      const { data, error, response } = await api.PATCH('/job-titles/{jobTitleId}', {
        params: { path: { jobTitleId } },
        body: { isActive },
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: refresh,
  })
}
