import type { QuestionContent, QuestionType } from './api'

/** The rules of the server (common/question_content.py), told before sending. */

export const MAX_OPTIONS = 8
export const MAX_ANSWERS = 20

export type Option = QuestionContent['options'][number]
export type ContentErrors = Partial<Record<'stem' | 'options' | 'answers' | 'explanation', string>>

export const hasOptions = (type: QuestionType) => type !== 'FILL' && type !== 'SHORT_TEXT'

const TWO_OPTIONS: Option[] = [
  { id: 'o1', text: '', isCorrect: true },
  { id: 'o2', text: '', isCorrect: false },
]
const TRUE_FALSE: Option[] = [
  { id: 'o1', text: 'Đúng', isCorrect: true },
  { id: 'o2', text: 'Sai', isCorrect: false },
]

export const BLANK: QuestionContent = {
  stem: '',
  options: TWO_OPTIONS,
  acceptedAnswers: [],
  explanation: null,
}

/** The same question as another type, keeping what still makes sense. */
export function withType(
  content: QuestionContent,
  from: QuestionType,
  to: QuestionType,
): QuestionContent {
  if (from === to) return content
  if (!hasOptions(to)) {
    return {
      ...content,
      options: [],
      acceptedAnswers: content.acceptedAnswers.length ? content.acceptedAnswers : [''],
    }
  }
  if (to === 'TRUE_FALSE') return { ...content, acceptedAnswers: [], options: TRUE_FALSE }
  const kept = from === 'TRUE_FALSE' || !hasOptions(from) ? TWO_OPTIONS : content.options
  const right = Math.max(0, kept.findIndex((o) => o.isCorrect))
  return {
    ...content,
    acceptedAnswers: [],
    options: to === 'MULTI' ? kept : kept.map((o, i) => ({ ...o, isCorrect: i === right })),
  }
}

export function newOption(options: Option[]): Option {
  let n = options.length + 1
  while (options.some((o) => o.id === `o${n}`)) n += 1
  return { id: `o${n}`, text: '', isCorrect: false }
}

/** As it is sent: no spaces around, no empty accepted answer. */
export const trimmed = (content: QuestionContent): QuestionContent => ({
  stem: content.stem.trim(),
  options: content.options.map((o) => ({ ...o, text: o.text.trim() })),
  acceptedAnswers: content.acceptedAnswers.map((a) => a.trim()).filter(Boolean),
  explanation: content.explanation?.trim() || null,
})

export function check(type: QuestionType, content: QuestionContent): ContentErrors {
  const { stem, options, acceptedAnswers, explanation } = content
  const errors: ContentErrors = {}
  if (!stem) errors.stem = 'Nhập nội dung câu hỏi.'
  else if (stem.length > 2000) errors.stem = 'Câu hỏi tối đa 2.000 ký tự.'
  if (hasOptions(type)) {
    const right = options.filter((o) => o.isCorrect).length
    if (options.some((o) => !o.text)) errors.options = 'Nhập đủ nội dung các phương án hoặc bỏ bớt.'
    else if (options.some((o) => o.text.length > 500)) {
      errors.options = 'Mỗi phương án tối đa 500 ký tự.'
    } else if (new Set(options.map((o) => o.text.toLowerCase())).size < options.length) {
      errors.options = 'Các phương án phải khác nhau.'
    } else if (type === 'MULTI' && right < 2) errors.options = 'Chọn ít nhất hai phương án đúng.'
    else if (right === 0) errors.options = 'Chọn phương án đúng.'
  } else if (type === 'FILL' && acceptedAnswers.length === 0) {
    errors.answers = 'Nhập ít nhất một đáp án được chấp nhận.'
  } else if (acceptedAnswers.some((a) => a.length > 500)) {
    errors.answers = 'Mỗi đáp án tối đa 500 ký tự.'
  }
  if ((explanation?.length ?? 0) > 2000) errors.explanation = 'Giải thích tối đa 2.000 ký tự.'
  return errors
}
