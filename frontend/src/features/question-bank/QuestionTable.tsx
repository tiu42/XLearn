import { Link } from '@tanstack/react-router'

import { Pill } from '@/components/app/course/Pill'
import { cn } from '@/lib/utils'

import type { QuestionRow } from './api'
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
  courseId,
  questions,
  stale,
}: {
  courseId: string
  questions: QuestionRow[]
  stale: boolean
}) {
  return (
    <div className={cn('overflow-x-auto border-t', stale && 'opacity-60')} aria-busy={stale}>
      <table className="w-full min-w-[760px]">
        <thead className="border-b">
          <tr>
            {['Câu hỏi', 'Loại', 'Độ khó', 'Trạng thái', 'Nguồn', 'Tỉ lệ đúng'].map((title) => (
              <th key={title} scope="col" className={HEAD}>
                {title}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y">
          {questions.map((question) => (
            <tr key={question.id} className="relative hover:bg-subtle/60">
              <td className={cn(CELL, 'max-w-[380px]')}>
                {/* The whole row is the link. */}
                <Link
                  to="/teach/courses/$courseId/questions/$questionId"
                  params={{ courseId, questionId: question.id }}
                  className="line-clamp-2 font-medium wrap-anywhere outline-none after:absolute after:inset-0 focus-visible:underline"
                >
                  {question.stem}
                </Link>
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
    </div>
  )
}

export function QuestionTableSkeleton() {
  return (
    <div role="status" className="flex flex-col gap-3 border-t p-5">
      <span className="sr-only">Đang tải…</span>
      {[0, 1, 2, 3, 4].map((i) => (
        <div key={i} className="h-12 rounded-lg bg-subtle motion-safe:animate-pulse" />
      ))}
    </div>
  )
}
