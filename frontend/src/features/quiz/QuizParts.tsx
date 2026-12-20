import type { ReactNode } from 'react'

/** Title of every quiz page, and the line under it (Figma 412:23241). */
export function QuizTitle({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1 wrap-anywhere">
      <h1 className="text-2xl leading-9 font-bold tracking-[-0.48px]">{title}</h1>
      <p className="text-sm leading-[21px] text-muted-foreground" aria-live="polite">
        {children}
      </p>
    </div>
  )
}

/** A note set by the instructor, as in Figma's grey strip (328:15148). */
export function Note({ children }: { children: ReactNode }) {
  return (
    <p className="rounded-lg bg-subtle px-3 py-2.5 text-xs leading-[18px] text-text-secondary">
      {children}
    </p>
  )
}
