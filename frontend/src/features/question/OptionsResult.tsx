import { cn } from '@/lib/utils'

import type { Option, QuestionType } from './answer'
import { ROW, type Mark } from './marks'
import { ChoiceIndicator } from './QuestionRenderer'

/**
 * The options of a graded question (Figma 325:14959, 325:15146), shared by quiz reviews and
 * in-video questions: every option, the learner's choice and the right one marked. Pass null
 * for what the settings hide; it is simply not marked.
 */
export function OptionsResult({
  type,
  options,
  selectedKeys,
  correctKeys,
  isCorrect,
  chooser = 'Bạn',
}: {
  type: QuestionType
  options: Option[]
  selectedKeys: string[]
  correctKeys: string[] | null
  isCorrect: boolean | null
  /** Whose choice it is, for a tag seen by someone else. */
  chooser?: string
}) {
  const multi = type === 'MULTI'
  const chosen = new Set(selectedKeys)
  // Without the right keys, a right answer still tells that every chosen key is right.
  const right = new Set(correctKeys ?? (isCorrect === true ? chosen : []))
  const known = correctKeys !== null || isCorrect !== null
  return (
    <ul className="flex flex-col gap-2.5" aria-label="Các đáp án">
      {options.map((option) => {
        const isChosen = chosen.has(option.key)
        const isRight = right.has(option.key)
        const mark: Mark = isRight
          ? 'right'
          : isChosen
            ? known
              ? 'wrong'
              : 'chosen'
            : 'plain'
        const tag = isChosen
          ? isRight
            ? `${chooser} chọn · Đúng`
            : `${chooser} chọn`
          : isRight
            ? 'Đáp án đúng'
            : null
        return (
          <li
            key={option.key}
            className={cn('flex items-center gap-3 rounded-[10px] px-4 py-[13px]', ROW[mark])}
          >
            <ChoiceIndicator
              multi={multi}
              selected={isChosen || isRight}
              tone={isRight ? 'success' : 'brand'}
            />
            <span
              className={cn(
                'min-w-0 flex-1 text-sm leading-[21px] wrap-anywhere',
                isRight && 'font-medium',
              )}
            >
              {option.key}.&nbsp; {option.text}
            </span>
            {tag ? (
              <span
                className={cn(
                  'shrink-0 text-xs leading-4 font-semibold',
                  isRight ? 'text-success' : 'text-primary',
                )}
              >
                {tag}
              </span>
            ) : null}
          </li>
        )
      })}
    </ul>
  )
}

/** The explanation under a graded question. */
export function Explanation({ text }: { text: string }) {
  return (
    <div className="flex flex-col gap-1 rounded-[10px] bg-panel px-4 py-3 text-[13px] leading-5">
      <p className="font-semibold">Giải thích</p>
      <p className="whitespace-pre-line text-muted-foreground wrap-anywhere">{text}</p>
    </div>
  )
}
