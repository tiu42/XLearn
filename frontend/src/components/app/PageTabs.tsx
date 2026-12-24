import type { ReactNode } from 'react'

/** One link of PageTabs. */
export const PAGE_TAB =
  'flex h-9 items-center gap-2 rounded-[9px] px-3.5 text-sm font-medium text-text-secondary outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 aria-[current=page]:bg-surface aria-[current=page]:font-semibold aria-[current=page]:text-foreground aria-[current=page]:shadow-sm'

/** The pages of a course or an exam, with the buttons of the open one on the same line. */
export function PageTabs({
  label,
  actions,
  children,
}: {
  label: string
  actions?: ReactNode
  children: ReactNode
}) {
  return (
    <div className="mb-5 flex flex-wrap items-center justify-between gap-x-4 gap-y-3">
      <nav aria-label={label} className="flex w-fit flex-wrap gap-1 rounded-xl bg-subtle p-1">
        {children}
      </nav>
      {actions ? (
        <div className="ml-auto flex flex-wrap items-center justify-end gap-3">{actions}</div>
      ) : null}
    </div>
  )
}

/** "Đã lưu thay đổi.", beside the title, so that the buttons do not move when it shows. */
export function SavedNotice({ icon, children }: { icon: ReactNode; children: ReactNode }) {
  return (
    <p role="status" className="mb-6 flex items-center gap-1.5 self-end text-[13px] text-success">
      {children ? (
        <>
          {icon}
          {children}
        </>
      ) : null}
    </p>
  )
}
