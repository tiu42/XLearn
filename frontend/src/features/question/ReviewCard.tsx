import { Pill } from '@/components/app/course/Pill'
import { cn } from '@/lib/utils'

import { ROW, type Mark } from './marks'
import { Explanation, OptionsResult } from './OptionsResult'

/** A reviewed question: the shape quizzes (UC-08) and exams (UC-12) share. */
export type ReviewItem = {
  position: number
  question: {
    type: 'SINGLE' | 'MULTI' | 'TRUE_FALSE' | 'FILL' | 'SHORT_TEXT'
    stem: string
    options?: { key: string; text: string }[] | null
  }
  response?: { selectedKeys?: string[] | null; textAnswer?: string | null } | null
  points: number
  score: number | null
  isCorrect: boolean | null
  correctKeys: string[] | null
  acceptedAnswers: string[] | null
  explanation: string | null
}

const POINTS = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 })

/**
 * One question of the review, as in the in-video question result (Figma 325:14959, 325:15146):
 * every option, the learner's choice and the right one marked, then the explanation. Fields
 * the review settings hide are null and simply not marked.
 */
export function ReviewCard({ item }: { item: ReviewItem }) {
  const stemId = `cau-${item.position}-de`
  const isText = item.question.type === 'FILL' || item.question.type === 'SHORT_TEXT'
  return (
    <article
      id={`cau-${item.position}`}
      aria-labelledby={stemId}
      className="flex scroll-mt-[84px] flex-col gap-[18px] rounded-2xl border bg-surface p-5 sm:p-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm leading-[21px]">
          <span className="font-semibold text-primary-700">Câu {item.position}</span>
          <span className="text-muted-foreground">
            {' '}
            · {item.score !== null ? `${POINTS.format(item.score)}/` : ''}
            {POINTS.format(item.points)} điểm
          </span>
        </p>
        {item.isCorrect === true ? <Pill tone="success">Đúng</Pill> : null}
        {item.isCorrect === false ? (
          <Pill tone="brand">{item.response ? 'Sai' : 'Chưa trả lời'}</Pill>
        ) : null}
      </div>
      <p
        id={stemId}
        className="text-lg leading-[27px] font-semibold whitespace-pre-line wrap-anywhere"
      >
        {item.question.stem}
      </p>
      {isText ? (
        <TextReview item={item} />
      ) : (
        <OptionsResult
          type={item.question.type}
          options={item.question.options ?? []}
          selectedKeys={item.response?.selectedKeys ?? []}
          correctKeys={item.correctKeys}
          isCorrect={item.isCorrect}
        />
      )}
      {item.explanation ? <Explanation text={item.explanation} /> : null}
    </article>
  )
}

function TextReview({ item }: { item: ReviewItem }) {
  const answer = item.response?.textAnswer?.trim()
  const mark: Mark =
    item.isCorrect === true ? 'right' : item.isCorrect === false ? 'wrong' : 'chosen'
  return (
    <div className="flex flex-col gap-2.5">
      <div className={cn('flex items-center gap-3 rounded-[10px] px-4 py-[13px]', ROW[mark])}>
        <span className="min-w-0 flex-1 text-sm leading-[21px] wrap-anywhere">
          {answer || <span className="text-muted-foreground italic">Chưa trả lời</span>}
        </span>
        {answer ? (
          <span
            className={cn(
              'shrink-0 text-xs leading-4 font-semibold',
              mark === 'right' ? 'text-success' : 'text-primary',
            )}
          >
            {mark === 'right' ? 'Bạn trả lời · Đúng' : 'Bạn trả lời'}
          </span>
        ) : null}
      </div>
      {item.acceptedAnswers?.length ? (
        <div className="flex items-center gap-3 rounded-[10px] border-[1.5px] border-success bg-success-subtle px-4 py-[13px]">
          <span className="min-w-0 flex-1 text-sm leading-[21px] font-medium wrap-anywhere">
            {item.acceptedAnswers.join(' / ')}
          </span>
          <span className="shrink-0 text-xs leading-4 font-semibold text-success">
            Đáp án đúng
          </span>
        </div>
      ) : null}
    </div>
  )
}
