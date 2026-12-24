import { useState, type ReactNode } from 'react'

import { SegmentedControl } from '@/components/app/SegmentedControl'
import type { CourseDetail } from '@/features/catalog/api'
import { CourseOutline } from '@/features/lesson/LessonFrame'
import type { CellState } from '@/features/question/cells'

export type { CellState }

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
        className="w-full"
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
