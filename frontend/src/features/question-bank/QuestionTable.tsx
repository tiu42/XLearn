import { STICKY_HEAD } from '@/components/app/FramePage'
import { Pill } from '@/components/app/course/Pill'
import { cn } from '@/lib/utils'

import type { QuestionRow } from './api'
import { QuestionLink, type Place } from './place'
import {
  DIFFICULTY_LABEL,
  QUESTION_STATUS_LABEL,
  QUESTION_STATUS_TONE,
  shareLabel,
  SOURCE_LABEL,
  TYPE_LABEL,
} from './format'

const HEAD = 'px-3 py-2.5 text-left text-xs font-medium text-muted-foreground first:pl-5 last:pr-5'
const CELL = 'px-3 py-3 align-middle text-sm leading-[21px] first:pl-5 last:pr-5'

export function QuestionTable({
  place,
  questions,
  stale,
}: {
  place: Place
  questions: QuestionRow[]
  stale: boolean
}) {
  return (
    <table
      aria-busy={stale}
      className={cn('w-full min-w-[860px]', stale && 'opacity-60 transition-opacity')}
    >
      <thead className={STICKY_HEAD}>
        <tr>
          {['Câu hỏi', 'Loại', 'Độ khó', 'Trạng thái', 'Nguồn', 'Tỉ lệ đúng'].map((title) => (
            <th key={title} scope="col" className={HEAD}>
              {title}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {questions.map((question) => (
          <tr key={question.id} className="relative border-t transition-colors hover:bg-muted/50">
            <td className={cn(CELL, 'w-1/2')}>
              {/* The whole row is the link. */}
              <QuestionLink
                place={place}
                questionId={question.id}
                className="line-clamp-2 scroll-mt-14 font-semibold wrap-anywhere outline-none after:absolute after:inset-0 focus-visible:underline"
              >
                {question.stem}
              </QuestionLink>
              <span className="block text-[13px] leading-5 text-muted-foreground">
                {question.topics.map((t) => t.name).join(', ') || 'Chưa gắn topic'}
              </span>
            </td>
            <td className={cn(CELL, 'whitespace-nowrap')}>{TYPE_LABEL[question.type]}</td>
            <td className={cn(CELL, 'whitespace-nowrap')}>
              {DIFFICULTY_LABEL[question.difficulty]}
            </td>
            <td className={CELL}>
              <Pill tone={QUESTION_STATUS_TONE[question.status]}>
                {QUESTION_STATUS_LABEL[question.status]}
              </Pill>
            </td>
            <td className={cn(CELL, 'whitespace-nowrap')}>{SOURCE_LABEL[question.source]}</td>
            <td className={cn(CELL, 'whitespace-nowrap')}>
              {question.correctPct === null ? '—' : shareLabel(question.correctPct)}
              <span className="block text-[13px] leading-5 text-muted-foreground">
                {question.answerCount} lượt
              </span>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export function QuestionTableSkeleton() {
  return (
    <div role="status" className="flex flex-col gap-3 p-5">
      <span className="sr-only">Đang tải…</span>
      {[0, 1, 2, 3, 4].map((i) => (
        <div key={i} className="h-12 rounded-lg bg-subtle motion-safe:animate-pulse" />
      ))}
    </div>
  )
}
