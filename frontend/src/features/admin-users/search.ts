import { z } from 'zod'

import { optionalParam, textParam } from '@/lib/search-params'

import type { components } from '@/lib/api-client/client'

type Role = components['schemas']['Role']
type UserStatus = components['schemas']['UserStatus']

/** /admin/users?q=&department=&jobTitle=&role=&status=&missing= */
export type UsersSearch = {
  q?: string
  department?: string
  jobTitle?: string
  role?: Role
  status?: UserStatus
  /** Accounts to look after, from the home page: no department, never signed in. */
  missing?: 'DEPARTMENT' | 'LOGIN'
}

const id = optionalParam(z.uuid())
const role = optionalParam(z.enum(['LEARNER', 'INSTRUCTOR', 'TRAINING_MANAGER', 'ADMIN']))
const status = optionalParam(z.enum(['ACTIVE', 'DISABLED']))
const missing = optionalParam(z.enum(['DEPARTMENT', 'LOGIN']))

export function parseUsersSearch(search: Record<string, unknown>): UsersSearch {
  return {
    q: textParam(search.q),
    department: id(search.department),
    jobTitle: id(search.jobTitle),
    role: role(search.role),
    status: status(search.status),
    missing: missing(search.missing),
  }
}
