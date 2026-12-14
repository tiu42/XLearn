import { redirect } from '@tanstack/react-router'

import { homePathFor, hasRole, type Me, type Role } from './api'

/**
 * For beforeLoad of signed-in routes: no session → /login (back here afterwards);
 * mustChangePassword → /change-password (10.2 __root).
 */
export function requireUser(me: Me | null, href: string): Me {
  if (!me) throw redirect({ to: '/login', search: { redirect: href } })
  if (me.mustChangePassword) throw redirect({ to: '/change-password' })
  return me
}

/** Role guard for the Teaching and Admin spaces. Admin passes every check (2.1). */
export function requireRole(me: Me | null, role: Role, href: string): Me {
  const user = requireUser(me, href)
  if (!hasRole(user, role) && !hasRole(user, 'ADMIN')) {
    throw redirect({ to: homePathFor(user) })
  }
  return user
}
