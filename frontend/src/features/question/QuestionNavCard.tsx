import type { ReactNode } from 'react'

import type { CellState } from './cells'
import { QuestionCell } from './QuestionCell'

/** The numbered grid of an attempt's questions (Figma 415:23216). */
export function QuestionNavCard({
  title,
  aside,
  cells,
  onPick,
  footer,
}: {
  title: string
  aside?: ReactNode
  cells: { position: number; state: CellState }[]
  onPick: (position: number) => void
  footer?: ReactNode
}) {
  return (
    <nav
      aria-label="Điều hướng câu hỏi"
      className="flex flex-col gap-4 rounded-xl border bg-surface p-5"
    >
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-base leading-6 font-semibold">{title}</h2>
        {aside}
      </div>
      <ol className="grid grid-cols-[repeat(auto-fill,40px)] gap-x-[19px] gap-y-3">
        {cells.map(({ position, state }) => (
          <li key={position}>
            <QuestionCell position={position} state={state} onPick={onPick} />
          </li>
        ))}
      </ol>
      {footer}
    </nav>
  )
}
