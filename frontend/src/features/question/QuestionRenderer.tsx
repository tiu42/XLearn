import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { Check } from 'lucide-react'

import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { cn } from '@/lib/utils'

import type { Answer, Option, QuestionType } from './answer'

/**
 * One question as a learner answers it (Figma "Answer Option" 212:12725), shared by quizzes,
 * in-video questions and exams (10.2 features/question). It never knows the right answer.
 */
// Typing is saved once the learner pauses (decided 18/12/2026).
const TYPING_PAUSE_MS = 800

export function QuestionRenderer({
  name,
  type,
  options,
  answer,
  onChange,
  labelledBy,
}: {
  /** Unique per question on the page: groups its radio buttons. */
  name: string
  type: QuestionType
  options: Option[] | null
  answer: Answer | null
  onChange: (answer: Answer | null) => void
  /** Id of the element holding the question stem. */
  labelledBy: string
}) {
  if (type === 'FILL' || type === 'SHORT_TEXT') {
    return (
      <TextAnswer
        key={name}
        long={type === 'SHORT_TEXT'}
        value={answer?.textAnswer ?? ''}
        labelledBy={labelledBy}
        onChange={(text) => onChange(text.trim() ? { textAnswer: text } : null)}
      />
    )
  }
  const multi = type === 'MULTI'
  const chosen = new Set(answer?.selectedKeys ?? [])
  const toggle = (key: string) => {
    let next: string[]
    if (multi) {
      next = chosen.has(key) ? [...chosen].filter((k) => k !== key) : [...chosen, key]
    } else {
      next = [key]
    }
    onChange(next.length ? { selectedKeys: next.sort() } : null)
  }
  return (
    <div
      role={multi ? 'group' : 'radiogroup'}
      aria-labelledby={labelledBy}
      className="flex flex-col gap-3"
    >
      {(options ?? []).map((option) => {
        const selected = chosen.has(option.key)
        return (
          <label
            key={option.key}
            className={cn(
              'flex cursor-pointer items-center gap-3 rounded-xl border bg-surface px-4 py-3.5 transition-colors has-focus-visible:ring-3 has-focus-visible:ring-ring/50',
              selected ? 'border-[1.5px] border-primary bg-brand-subtle' : 'hover:bg-panel',
            )}
          >
            <input
              type={multi ? 'checkbox' : 'radio'}
              name={name}
              value={option.key}
              checked={selected}
              onChange={() => toggle(option.key)}
              className="peer sr-only"
            />
            <ChoiceIndicator multi={multi} selected={selected} />
            <span
              className={cn(
                'shrink-0 text-sm leading-[21px] font-semibold',
                selected ? 'text-primary-700' : 'text-text-secondary',
              )}
            >
              {option.key}.
            </span>
            <span className="min-w-0 flex-1 text-[15px] leading-6 wrap-anywhere">{option.text}</span>
          </label>
        )
      })}
    </div>
  )
}

/** The radio or check box drawn in front of an option; green marks a right answer in reviews. */
export function ChoiceIndicator({
  multi,
  selected,
  tone = 'brand',
}: {
  multi: boolean
  selected: boolean
  tone?: 'brand' | 'success'
}) {
  const fill = tone === 'success' ? 'bg-success' : 'bg-primary'
  return (
    <span
      aria-hidden
      className={cn(
        'flex size-[18px] shrink-0 items-center justify-center border-[1.5px]',
        multi ? 'rounded-[5px]' : 'rounded-full',
        !selected && 'border-input bg-surface',
        selected && (tone === 'success' ? 'border-success' : 'border-primary'),
        selected && multi && cn(fill, 'text-primary-foreground'),
      )}
    >
      {selected && multi ? <Check className="size-3" strokeWidth={3} /> : null}
      {selected && !multi ? <span className={cn('size-2.5 rounded-full', fill)} /> : null}
    </span>
  )
}

function TextAnswer({
  long,
  value,
  labelledBy,
  onChange,
}: {
  /** SHORT_TEXT (exams only): a few sentences, in a text area. */
  long: boolean
  value: string
  labelledBy: string
  onChange: (text: string) => void
}) {
  const [text, setText] = useState(value)
  const sent = useRef(value)
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)
  const commit = (next: string) => {
    clearTimeout(timer.current)
    if (next === sent.current) return
    sent.current = next
    onChange(next)
  }
  // Leaving the question (unmount) must not lose what was typed.
  const onLeave = useEffectEvent(() => commit(text))
  useEffect(() => () => onLeave(), [])

  const props = {
    'aria-labelledby': labelledBy,
    value: text,
    placeholder: 'Nhập câu trả lời của bạn',
    autoComplete: 'off',
    onChange: (event: { target: { value: string } }) => {
      const next = event.target.value
      setText(next)
      clearTimeout(timer.current)
      timer.current = setTimeout(() => commit(next), TYPING_PAUSE_MS)
    },
    onBlur: () => commit(text),
  }
  return long ? (
    <Textarea {...props} maxLength={20000} rows={6} className="text-[15px] leading-6" />
  ) : (
    <Input {...props} maxLength={2000} className="h-12 text-[15px]" />
  )
}
