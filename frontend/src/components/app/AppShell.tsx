import type { ReactNode } from 'react'
import { Link } from '@tanstack/react-router'
import type { LinkProps } from '@tanstack/react-router'

import { cn } from '@/lib/utils'
import { UserMenu } from '@/features/auth/UserMenu'
import type { Me } from '@/features/auth/api'

export type NavItem = {
  label: string
  /** Leave out while the page is not built yet: the item shows as disabled. */
  to?: LinkProps['to']
}

export type Space = 'learn' | 'teach' | 'admin'

const SPACES: { id: Space; label: string; to: LinkProps['to']; role?: 'INSTRUCTOR' | 'ADMIN' }[] =
  [
    { id: 'learn', label: 'Học tập', to: '/' },
    { id: 'teach', label: 'Giảng dạy', to: '/teach', role: 'INSTRUCTOR' },
    { id: 'admin', label: 'Quản trị', to: '/admin', role: 'ADMIN' },
  ]

type AppShellProps = {
  space: Space
  nav: NavItem[]
  me: Me
  children: ReactNode
}

/**
 * Layout of the three spaces (4.3): sidebar of 240 px with the space's first-level
 * items. The space switcher shows only the spaces the user's roles open, and only
 * when there are at least two. Admin can open the Teaching space too (2.1).
 */
export function AppShell({ space, nav, me, children }: AppShellProps) {
  const isAdmin = me.roles.includes('ADMIN')
  const spaces = SPACES.filter((s) => !s.role || me.roles.includes(s.role) || isAdmin)

  return (
    <div className="flex min-h-svh">
      <aside className="sticky top-0 flex h-svh w-60 shrink-0 flex-col border-r bg-sidebar">
        <div className="flex h-14 items-center px-4 text-lg font-bold text-primary-700">
          XLearn
        </div>
        {spaces.length > 1 ? (
          <div className="flex gap-1 px-3 pb-3">
            {spaces.map((s) => (
              <Link
                key={s.id}
                to={s.to}
                className={cn(
                  'rounded-md px-2 py-1 text-xs font-medium',
                  s.id === space
                    ? 'bg-primary text-primary-foreground'
                    : 'text-muted-foreground hover:bg-muted',
                )}
              >
                {s.label}
              </Link>
            ))}
          </div>
        ) : null}
        <nav className="flex flex-1 flex-col gap-0.5 px-3">
          {nav.map((item) =>
            item.to ? (
              <Link
                key={item.label}
                to={item.to}
                activeOptions={{ exact: true }}
                className="rounded-md px-3 py-2 text-sm hover:bg-muted"
                activeProps={{ className: 'bg-muted font-medium text-primary-700' }}
              >
                {item.label}
              </Link>
            ) : (
              <span
                key={item.label}
                aria-disabled="true"
                className="cursor-not-allowed rounded-md px-3 py-2 text-sm text-muted-foreground/60"
              >
                {item.label}
              </span>
            ),
          )}
        </nav>
        <div className="p-3">
          <UserMenu me={me} />
        </div>
      </aside>
      <main className="flex-1 p-6">{children}</main>
    </div>
  )
}
