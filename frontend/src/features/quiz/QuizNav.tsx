import { useState, type ReactNode } from 'react'

import { SegmentedControl } from '@/components/app/SegmentedControl'
import type { CourseDetail } from '@/features/catalog/api'
import { CourseOutline } from '@/features/lesson/LessonFrame'
import { cn } from '@/lib/utils'

export type CellState = 'empty' | 'answered' | 'current' | 'flagged' | 'right' | 'wrong' | 'done'

// Figma "Question Cell" (212:12734), plus right / wrong for the review (328:14896).
const CELL: Record<CellState, string> = {
  empty: 'border-input bg-surface text-text-secondary',
  answered: 'border-foreground bg-foreground text-primary-foreground',
  current: 'border-2 border-primary bg-surface text-primary-700',
  flagged: 'border-warning bg-warning-subtle text-warning',
  right: 'border-success bg-success text-primary-foreground',
  wrong: 'border-primary bg-primary text-primary-foreground',
  done: 'border-input bg-subtle text-foreground',
}

const CELL_LABEL: Record<CellState, string> = {
  empty: 'chưa trả lời',
  answered: 'đã trả lời',
  current: 'đang xem',
  flagged: 'đánh dấu xem lại',
  right: 'đúng',
  wrong: 'sai',
  done: '',
}

/** The numbered grid of an attempt's questions (Figma 415:23216). */
export function QuizNavCard({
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
          </li>
        ))}
      </ol>
      {footer}
    </nav>
  )
}

/** Side panel of an attempt and its review: the questions, or the course outline. */
export function QuizSidePanel({
  course,
  lessonId,
  nav,
}: {
  course: CourseDetail
  lessonId: string
  nav: ReactNode
}) {
  const [tab, setTab] = useState<'quiz' | 'course'>('quiz')
  return (
    <div className="flex flex-col gap-[18px]">
      <SegmentedControl
        label="Chọn bảng"
        value={tab}
        onChange={setTab}
        itemClassName="flex-1 px-1.5 text-[13px] leading-[19.5px] font-medium whitespace-nowrap aria-pressed:font-semibold"
        options={[
          { value: 'quiz', label: 'Điều hướng quiz', content: <TabLabel text="Điều hướng quiz" /> },
          {
            value: 'course',
            label: 'Nội dung khóa học',
            content: <TabLabel text="Nội dung khóa học" />,
          },
        ]}
      />
      {tab === 'quiz' ? nav : <CourseOutline course={course} lessonId={lessonId} />}
    </div>
  )
}

/** Keeps the width of the bold label, so the tabs do not wrap or move when one is picked. */
function TabLabel({ text }: { text: string }) {
  return (
    <span className="grid">
      <span aria-hidden className="invisible col-start-1 row-start-1 font-semibold">
        {text}
      </span>
      <span className="col-start-1 row-start-1">{text}</span>
    </span>
  )
}
