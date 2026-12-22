import type { LinkProps } from '@tanstack/react-router'

import { hasRole, type Me } from '@/features/auth/api'

export type Space = 'learn' | 'teach' | 'admin'

type SpaceInfo = {
  id: Space
  to: LinkProps['to']
  role: string
  description: string
  needs?: 'INSTRUCTOR' | 'ADMIN'
}

export const SPACES: SpaceInfo[] = [
  { id: 'learn', to: '/', role: 'Learner', description: 'Học tập' },
  {
    id: 'teach',
    to: '/teach',
    role: 'Instructor',
    description: 'Soạn và quản lý khóa học',
    needs: 'INSTRUCTOR',
  },
  { id: 'admin', to: '/admin', role: 'Admin', description: 'Quản trị hệ thống', needs: 'ADMIN' },
]

/** Spaces the user's roles open. Admin can open the Teaching space too (2.1). */
export function spacesOf(me: Me): SpaceInfo[] {
  return SPACES.filter(
    (s) => !s.needs || hasRole(me, s.needs) || me.roles.includes('ADMIN'),
  ).map((s) =>
    s.id === 'teach' && me.roles.includes('TRAINING_MANAGER')
      ? { ...s, role: 'Training Manager', description: 'Quản lý đào tạo' }
      : s,
  )
}
