import type { ReactNode } from 'react'

import { BookIcon } from './BookIcon'

type EmptyStateProps = {
  title: string
  description: string
  action?: ReactNode
  /** 28 px; the book by default. */
  icon?: ReactNode
}

/** Figma "Trạng thái rỗng" (363:21210). */
export function EmptyState({ title, description, action, icon }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-2xl border bg-card px-6 py-24 text-center">
      <span className="rounded-full bg-brand-subtle p-[18px] [&_svg]:size-7">
        {icon ?? <BookIcon />}
      </span>
      <h2 className="text-lg leading-[26px] font-semibold tracking-[-0.18px]">{title}</h2>
      <p className="max-w-[440px] text-sm leading-[21px] text-muted-foreground">{description}</p>
      {action}
    </div>
  )
}
