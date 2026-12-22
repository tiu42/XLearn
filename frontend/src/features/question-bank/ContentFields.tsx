import { useId } from 'react'
import { Plus, X } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { FormField } from '@/features/auth/FormField'

import type { QuestionContent, QuestionType } from './api'
import {
  hasOptions,
  MAX_ANSWERS,
  MAX_OPTIONS,
  newOption,
  type ContentErrors,
  type Option,
} from './content'
import { letterOf } from './format'

/** The text, the options or accepted answers, and the explanation of a question. */
export function ContentFields({
  type,
  content,
  errors,
  onChange,
}: {
  type: QuestionType
  content: QuestionContent
  errors: ContentErrors
  onChange: (content: QuestionContent) => void
}) {
  const uid = useId()
  return (
    <>
      <FormField id={`${uid}-stem`} label="Câu hỏi" error={errors.stem}>
        <Textarea
          id={`${uid}-stem`}
          className="min-h-24"
          value={content.stem}
          aria-invalid={Boolean(errors.stem)}
          aria-describedby={errors.stem ? `${uid}-stem-error` : undefined}
          onChange={(event) => onChange({ ...content, stem: event.target.value })}
        />
      </FormField>
      {hasOptions(type) ? (
        <Options type={type} content={content} error={errors.options} onChange={onChange} />
      ) : (
        <Answers type={type} content={content} error={errors.answers} onChange={onChange} />
      )}
      <FormField
        id={`${uid}-why`}
        label="Giải thích (không bắt buộc)"
        error={errors.explanation}
      >
        <Textarea
          id={`${uid}-why`}
          className="min-h-20"
          value={content.explanation ?? ''}
          aria-invalid={Boolean(errors.explanation)}
          aria-describedby={errors.explanation ? `${uid}-why-error` : undefined}
          onChange={(event) => onChange({ ...content, explanation: event.target.value || null })}
        />
      </FormField>
    </>
  )
}

type FieldsProps = {
  type: QuestionType
  content: QuestionContent
  error: string | undefined
  onChange: (content: QuestionContent) => void
}

function ErrorText({ id, children }: { id: string; children: string | undefined }) {
  return children ? (
    <p id={id} role="alert" className="text-[13px] leading-5 text-destructive">
      {children}
    </p>
  ) : null
}

function Options({ type, content, error, onChange }: FieldsProps) {
  const uid = useId()
  const { options } = content
  const many = type === 'MULTI'
  const fixed = type === 'TRUE_FALSE'
  const set = (next: Option[]) => onChange({ ...content, options: next })
  const setOne = (id: string, change: Partial<Option>) =>
    set(options.map((o) => (o.id === id ? { ...o, ...change } : o)))
  return (
    <fieldset
      className="flex flex-col gap-2"
      aria-describedby={error ? `${uid}-error` : undefined}
    >
      <legend className="mb-1.5 text-sm leading-[21px] font-semibold">
        Phương án{' '}
        <span className="text-[13px] font-normal text-muted-foreground">
          · {many ? 'đánh dấu mọi phương án đúng' : 'đánh dấu phương án đúng'}
        </span>
      </legend>
      {options.map((option, index) => (
        <div key={option.id} className="flex items-center gap-2.5">
          <input
            type={many ? 'checkbox' : 'radio'}
            name={`${uid}-right`}
            aria-label={`Phương án ${letterOf(index)} là đáp án đúng`}
            className="size-[18px] shrink-0 accent-primary"
            checked={option.isCorrect}
            onChange={(event) =>
              many
                ? setOne(option.id, { isCorrect: event.target.checked })
                : set(options.map((o) => ({ ...o, isCorrect: o.id === option.id })))
            }
          />
          <span aria-hidden className="w-4 text-sm font-semibold text-muted-foreground">
            {letterOf(index)}
          </span>
          {fixed ? (
            <span className="text-sm leading-10">{option.text}</span>
          ) : (
            <>
              <Input
                className="h-10"
                aria-label={`Phương án ${letterOf(index)}`}
                value={option.text}
                onChange={(event) => setOne(option.id, { text: event.target.value })}
              />
              <Button
                type="button"
                variant="ghost"
                size="icon"
                aria-label={`Bỏ phương án ${letterOf(index)}`}
                disabled={options.length <= 2}
                onClick={() => set(options.filter((o) => o.id !== option.id))}
              >
                <X aria-hidden />
              </Button>
            </>
          )}
        </div>
      ))}
      <ErrorText id={`${uid}-error`}>{error}</ErrorText>
      {fixed || options.length >= MAX_OPTIONS ? null : (
        <Button
          type="button"
          variant="ghost"
          size="s"
          className="self-start"
          onClick={() => set([...options, newOption(options)])}
        >
          <Plus aria-hidden />
          Thêm phương án
        </Button>
      )}
    </fieldset>
  )
}

function Answers({ type, content, error, onChange }: FieldsProps) {
  const uid = useId()
  const answers = content.acceptedAnswers
  const set = (next: string[]) => onChange({ ...content, acceptedAnswers: next })
  return (
    <fieldset
      className="flex flex-col gap-2"
      aria-describedby={error ? `${uid}-about ${uid}-error` : `${uid}-about`}
    >
      <legend className="text-sm leading-[21px] font-semibold">
        Đáp án được chấp nhận{type === 'SHORT_TEXT' ? ' (không bắt buộc)' : ''}
      </legend>
      <p id={`${uid}-about`} className="text-[13px] leading-5 text-muted-foreground">
        Không phân biệt hoa thường, dấu và khoảng trắng thừa.
        {type === 'SHORT_TEXT' ? ' Câu trả lời khác các đáp án này sẽ chờ bạn chấm tay.' : ''}
      </p>
      {answers.map((answer, index) => (
        <div key={index} className="flex items-center gap-2">
          <Input
            className="h-10"
            aria-label={`Đáp án ${index + 1}`}
            value={answer}
            onChange={(event) =>
              set(answers.map((a, i) => (i === index ? event.target.value : a)))
            }
          />
          <Button
            type="button"
            variant="ghost"
            size="icon"
            aria-label={`Bỏ đáp án ${index + 1}`}
            onClick={() => set(answers.filter((_, i) => i !== index))}
          >
            <X aria-hidden />
          </Button>
        </div>
      ))}
      <ErrorText id={`${uid}-error`}>{error}</ErrorText>
      {answers.length >= MAX_ANSWERS ? null : (
        <Button
          type="button"
          variant="ghost"
          size="s"
          className="self-start"
          onClick={() => set([...answers, ''])}
        >
          <Plus aria-hidden />
          Thêm đáp án
        </Button>
      )}
    </fieldset>
  )
}
