import { useState, type ReactNode } from 'react'

import { SegmentedControl } from '@/components/app/SegmentedControl'
import type { CourseDetail } from '@/features/catalog/api'
import { CourseOutline } from '@/features/lesson/LessonFrame'
import type { CellState } from '@/features/question/cells'
import { QuestionCell } from '@/features/question/QuestionCell'

export type { CellState }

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
            <QuestionCell position={position} state={state} onPick={onPick} />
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
