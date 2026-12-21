import type { ReactNode } from 'react'

import { Avatar, AvatarFallback } from '@/components/ui/avatar'
import { cn } from '@/lib/utils'

/** Vietnamese names end with the given name: "Nguyễn Minh Anh" → "MA" (as in Figma). */
function initials(name: string): string {
  return name
    .trim()
    .split(/\s+/)
    .slice(-2)
    .map((part) => part[0]?.toUpperCase() ?? '')
    .join('')
}

export function PersonAvatar({ name, className }: { name: string; className?: string }) {
  return (
    <Avatar aria-hidden className={cn('size-9 after:hidden', className)}>
      <AvatarFallback className="bg-brand-subtle text-[13px] font-semibold text-primary-700">
        {initials(name)}
      </AvatarFallback>
    </Avatar>
  )
}

/** Avatar, name and a line under it (Figma 339:15859). */
export function Person({ name, children }: { name: string; children: ReactNode }) {
  return (
    <span className="flex min-w-0 flex-1 items-center gap-2.5">
      <PersonAvatar name={name} />
      <span className="min-w-0">
        <span className="block truncate text-sm leading-[21px] font-semibold">{name}</span>
        <span className="block truncate text-[13px] leading-5 text-muted-foreground">
          {children}
        </span>
      </span>
    </span>
  )
}
