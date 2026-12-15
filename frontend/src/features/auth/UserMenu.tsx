import { useQueryClient } from '@tanstack/react-query'
import { Link, useRouter } from '@tanstack/react-router'
import { Check, ChevronDown } from 'lucide-react'

import { spacesOf, type Space } from '@/components/app/spaces'
import { Avatar, AvatarFallback } from '@/components/ui/avatar'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { cn } from '@/lib/utils'

import { logout, type Me } from './api'

/** Vietnamese names end with the given name: "Nguyễn Minh Anh" → "MA" (as in Figma). */
function initials(name: string): string {
  return name
    .trim()
    .split(/\s+/)
    .slice(-2)
    .map((part) => part[0]?.toUpperCase() ?? '')
    .join('')
}

/** Line under the name, by space (Figma 318:17170, 346:18053, 356:20400). */
function subtitle(me: Me, space: Space): string {
  if (space === 'teach') return 'Giảng viên'
  if (space === 'admin') return 'Quản trị hệ thống'
  return me.departmentName ?? me.email
}

type UserMenuProps = { me: Me; space: Space; collapsed: boolean }

/** Account card at the bottom of the sidebar: switch role, sign out (Figma 363:20897). */
export function UserMenu({ me, space, collapsed }: UserMenuProps) {
  const router = useRouter()
  const queryClient = useQueryClient()
  const spaces = spacesOf(me)

  async function signOut() {
    await logout().catch(() => undefined)
    queryClient.clear()
    await router.invalidate()
    await router.navigate({ to: '/login' })
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        aria-label={`Tài khoản: ${me.displayName}`}
        title={collapsed ? me.displayName : undefined}
        className={cn(
          'flex shrink-0 items-center gap-3 rounded-xl text-left outline-none hover:bg-subtle focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset',
          collapsed ? 'p-1' : 'w-full border bg-surface p-3',
        )}
      >
        <Avatar className="size-9 after:hidden">
          <AvatarFallback className="bg-brand-subtle text-[13px] font-semibold text-primary-700">
            {initials(me.displayName)}
          </AvatarFallback>
        </Avatar>
        {collapsed ? null : (
          <>
            <span className="min-w-0 flex-1 leading-normal">
              <span className="block truncate text-sm leading-[18px] font-semibold">
                {me.displayName}
              </span>
              <span className="block truncate text-xs leading-4 text-muted-foreground">
                {subtitle(me, space)}
              </span>
            </span>
            {space === 'learn' ? null : (
              <ChevronDown strokeWidth={1.8} className="size-4 shrink-0 text-text-secondary" />
            )}
          </>
        )}
      </DropdownMenuTrigger>
      <DropdownMenuContent
        side="top"
        align="start"
        alignOffset={-6}
        sideOffset={12}
        className="flex w-[232px] flex-col gap-0.5 rounded-xl border p-2 shadow-[0_8px_24px_0_#00000026] ring-0"
      >
        {spaces.length > 1 ? (
          <>
            <DropdownMenuLabel className="px-2.5 py-1.5 leading-4">Chuyển vai trò</DropdownMenuLabel>
            {spaces.map((s) => {
              const current = s.id === space
              return (
                <DropdownMenuItem
                  key={s.id}
                  asChild
                  className={cn(
                    'gap-2.5 rounded-lg px-2.5 py-2 focus:bg-subtle',
                    current && 'bg-brand-subtle focus:bg-brand-subtle',
                  )}
                >
                  <Link to={s.to} aria-current={current || undefined}>
                    <span className="flex min-w-0 flex-1 flex-col gap-px">
                      <span
                        className={cn(
                          'leading-[21px] font-semibold',
                          current && 'text-primary-700!',
                        )}
                      >
                        {s.role}
                      </span>
                      <span className="text-[13px] leading-5 text-muted-foreground!">
                        {s.description}
                      </span>
                    </span>
                    {current ? <Check strokeWidth={1.8} className="text-text-secondary" /> : null}
                  </Link>
                </DropdownMenuItem>
              )
            })}
            <DropdownMenuSeparator className="mx-0 my-0" />
          </>
        ) : null}
        {/* SCR-L14 is not built yet. */}
        <DropdownMenuItem disabled className="px-2.5 py-1 leading-[21px]">
          Hồ sơ cá nhân
        </DropdownMenuItem>
        <DropdownMenuItem
          className="px-2.5 py-1 leading-[21px] text-primary-700 focus:bg-brand-subtle focus:text-primary-700"
          onSelect={() => void signOut()}
        >
          Đăng xuất
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
