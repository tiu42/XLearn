import { cn } from '@/lib/utils'

import { CELL, type CellState } from './cells'

const CELL_LABEL: Record<CellState, string> = {
  empty: 'chưa trả lời',
  answered: 'đã trả lời',
  current: 'đang xem',
  flagged: 'đánh dấu xem lại',
  right: 'đúng',
  wrong: 'sai',
  done: '',
}

/** One 40 px cell of the question grid: goes to its question. */
export function QuestionCell({
  position,
  state,
  onPick,
}: {
  position: number
  state: CellState
  onPick: (position: number) => void
}) {
  return (
    <button
      type="button"
      onClick={() => onPick(position)}
      aria-current={state === 'current' ? 'step' : undefined}
      aria-label={`Câu ${position}${CELL_LABEL[state] ? `, ${CELL_LABEL[state]}` : ''}`}
      className={cn(
        'flex size-10 items-center justify-center rounded-[10px] border text-sm leading-[21px] font-semibold outline-none focus-visible:ring-3 focus-visible:ring-ring/50',
        CELL[state],
      )}
    >
      {position}
    </button>
  )
}
