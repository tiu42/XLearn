import type { ReactNode } from 'react'
import { Link } from '@tanstack/react-router'
import type { LinkProps } from '@tanstack/react-router'

import { cn } from '@/lib/utils'

export type NavItem = {
  label: string
  /** Leave out while the page is not built yet: the item shows as disabled. */
  to?: LinkProps['to']
}

export type Space = 'learn' | 'teach' | 'admin'

const SPACES: { id: Space; label: string; to: LinkProps['to'] }[] = [
  { id: 'learn', label: 'Học tập', to: '/' },
  { id: 'teach', label: 'Giảng dạy', to: '/teach' },
  { id: 'admin', label: 'Quản trị', to: '/admin' },
]

type AppShellProps = {
  space: Space
  nav: NavItem[]
  children: ReactNode
}

/**
 * Layout of the three spaces (4.3): space switcher top left, sidebar of 240 px
 * with the space's first-level items, no group titles.
 * TODO(UC-01): show only the spaces the user's roles allow.
 */
export function AppShell({ space, nav, children }: AppShellProps) {
  return (
    <div className="flex min-h-svh">
      <aside className="flex w-60 shrink-0 flex-col border-r bg-sidebar">
        <div className="flex h-14 items-center px-4 text-lg font-bold text-primary-700">
          XLearn
        </div>
        <div className="flex gap-1 px-3 pb-3">
          {SPACES.map((s) => (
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
        <nav className="flex flex-col gap-0.5 px-3">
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
      </aside>
      <main className="flex-1 p-6">{children}</main>
    </div>
  )
}
