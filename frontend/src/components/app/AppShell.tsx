import { useEffect, type ReactNode } from 'react'
import { Link } from '@tanstack/react-router'
import type { LinkProps } from '@tanstack/react-router'

import logoIcon from '@/assets/brand/logo-icon.svg'
import { UserMenu } from '@/features/auth/UserMenu'
import type { Me } from '@/features/auth/api'
import { cn } from '@/lib/utils'

import { ScrollArea } from './ScrollArea'
import { SidebarIcon, type SidebarIconName } from './SidebarIcon'
import { rememberSpace } from './space-memory'
import { SPACES, type Space } from './spaces'
import { useSidebarCollapsed } from './use-sidebar-collapsed'

export type NavItem = {
  label: string
  icon: SidebarIconName
  /** Leave out while the page is not built yet: the item shows but cannot be opened. */
  to?: LinkProps['to']
  /** A count shown after the label (unread notifications); hidden when 0. */
  badge?: number
}

type AppShellProps = {
  space: Space
  nav: NavItem[]
  /** The item to highlight when the URL does not tell; null for none. */
  activeTo?: NavItem['to'] | null
  me: Me
  children: ReactNode
}

const FOCUS = 'outline-none focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset'
const ITEM =
  'group/nav relative flex h-11 shrink-0 items-center gap-3 overflow-hidden rounded-[10px] px-3 text-sm leading-[21px] font-medium whitespace-nowrap text-text-secondary'

function NavEntry({
  item,
  activeTo,
  collapsed,
}: {
  item: NavItem
  activeTo: AppShellProps['activeTo']
  collapsed: boolean
}) {
  const content = (
    <>
      <span className="absolute top-2.5 left-0 hidden h-6 w-[3px] rounded-r-[3px] bg-primary group-data-[status=active]/nav:block" />
      <SidebarIcon name={item.icon} />
      <span className={cn(collapsed && 'sr-only')}>{item.label}</span>
      {item.badge ? (
        <span
          aria-label={`${item.badge} chưa đọc`}
          className={cn(
            'rounded-full bg-primary text-[11px] leading-[18px] font-semibold text-primary-foreground',
            collapsed ? 'absolute top-1.5 right-1.5 size-2 overflow-hidden text-transparent' : 'ml-auto min-w-[18px] px-1.5 text-center',
          )}
        >
          {item.badge > 99 ? '99+' : item.badge}
        </span>
      ) : null}
    </>
  )
  if (!item.to) {
    return (
      <span
        aria-disabled="true"
        title={`${item.label} (đang được xây dựng)`}
        className={cn(ITEM, 'cursor-not-allowed')}
      >
        {content}
      </span>
    )
  }
  return (
    <Link
      to={item.to}
      title={collapsed ? item.label : undefined}
      // A space's home page would otherwise match every page under it; with activeTo the
      // URL must not light up a second item.
      activeOptions={{
        exact: activeTo !== undefined || SPACES.some((s) => s.to === item.to),
        includeSearch: false,
      }}
      data-status={activeTo === item.to ? 'active' : undefined}
      aria-current={activeTo === item.to ? 'true' : undefined}
      className={cn(
        ITEM,
        FOCUS,
        'hover:bg-subtle data-[status=active]:bg-brand-subtle data-[status=active]:font-semibold data-[status=active]:text-primary-700',
      )}
    >
      {content}
    </Link>
  )
}

/**
 * Layout of the three spaces (4.3). Sidebar from Figma: 248 px (318:17170) or 72 px with
 * icons only (318:17408). The account card opens the role switcher.
 */
export function AppShell({ space, nav, activeTo, me, children }: AppShellProps) {
  const [collapsed, setCollapsed] = useSidebarCollapsed(me.id)
  useEffect(() => rememberSpace(space), [space])

  return (
    <div className="flex min-h-svh">
      <aside
        className={cn(
          'sticky top-0 flex h-svh shrink-0 flex-col gap-7 overflow-hidden bg-surface px-3.5 pt-[22px] pb-4 transition-[width] duration-200 motion-reduce:transition-none',
          collapsed ? 'w-[72px]' : 'w-[248px]',
        )}
      >
        {collapsed ? (
          <button
            type="button"
            aria-label="Mở rộng thanh bên"
            title="Mở rộng thanh bên"
            aria-expanded={false}
            onClick={() => setCollapsed(false)}
            className={cn(
              'group/brand flex h-10 w-11 shrink-0 items-center justify-center rounded-[10px] hover:bg-subtle',
              FOCUS,
            )}
          >
            <img
              src={logoIcon}
              alt=""
              className="size-10 group-hover/brand:hidden group-focus-visible/brand:hidden"
            />
            <span className="hidden group-hover/brand:flex group-focus-visible/brand:flex">
              <SidebarIcon name="expand" />
            </span>
          </button>
        ) : (
          <div className="flex h-10 shrink-0 items-center justify-between">
            <div role="img" aria-label="XLearn" className="flex items-center">
              <img src={logoIcon} alt="" className="mr-px ml-0.5 size-10" />
              <span className="text-[22px] leading-none font-semibold tracking-[1px]">LEARN</span>
            </div>
            <button
              type="button"
              aria-label="Thu gọn thanh bên"
              title="Thu gọn thanh bên"
              aria-expanded
              onClick={() => setCollapsed(true)}
              className={cn(
                'flex size-8 items-center justify-center rounded-[10px] hover:bg-subtle',
                FOCUS,
              )}
            >
              <SidebarIcon name="collapse" />
            </button>
          </div>
        )}
        <nav
          aria-label="Điều hướng chính"
          className="flex min-h-0 flex-1 flex-col"
        >
          <ScrollArea className="min-h-0 flex-1" contentClassName="flex flex-col gap-0.5">
            {nav.map((item) => (
              <NavEntry key={item.label} item={item} activeTo={activeTo} collapsed={collapsed} />
            ))}
          </ScrollArea>
        </nav>
        <UserMenu me={me} space={space} collapsed={collapsed} />
      </aside>
      <main className="min-w-0 flex-1 px-10 py-7">
        {/* Learner pages keep their width when the sidebar collapses: the 176 px it frees
            (248 - 72) become margins. Same transition as the sidebar, so nothing resizes. */}
        <div
          className={cn(
            'mx-auto max-w-full transition-[max-width] duration-200 motion-reduce:transition-none',
            collapsed && space === 'learn' && 'lg:max-w-[calc(100%-176px)]',
          )}
        >
          {children}
        </div>
      </main>
    </div>
  )
}
