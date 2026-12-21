import type { Difficulty, QuestionStatus, QuestionType, Source, Usage } from './api'

export const TYPE_LABEL: Record<QuestionType, string> = {
  SINGLE: '1 đáp án',
  MULTI: 'Nhiều đáp án',
  TRUE_FALSE: 'Đúng / Sai',
  FILL: 'Điền từ',
  SHORT_TEXT: 'Tự luận ngắn',
}

export const DIFFICULTY_LABEL: Record<Difficulty, string> = {
  EASY: 'Dễ',
  MEDIUM: 'Trung bình',
  HARD: 'Khó',
}

export const QUESTION_STATUS_LABEL: Record<QuestionStatus, string> = {
  DRAFT: 'Nháp',
  APPROVED: 'Đã duyệt',
  REJECTED: 'Từ chối',
  RETIRED: 'Ngưng dùng',
}

export const QUESTION_STATUS_TONE = {
  DRAFT: 'warning',
  APPROVED: 'success',
  REJECTED: 'neutral',
  RETIRED: 'neutral',
} as const

export const SOURCE_LABEL: Record<Source, string> = {
  MANUAL: 'Soạn tay',
  AI: 'AI',
  IMPORT: 'Nhập file',
}

export const USAGE_LABEL: Record<Usage, string> = {
  PRACTICE: 'Luyện tập',
  EXAM: 'Kỳ thi',
  BOTH: 'Cả hai',
}

export const optionsOf = <T extends string>(labels: Record<T, string>) =>
  (Object.entries(labels) as [T, string][]).map(([value, label]) => ({ value, label }))

/** "66,7%" */
export const shareLabel = (pct: number) => `${pct.toLocaleString('vi-VN')}%`

/** A to H, as learners see them. */
export const letterOf = (index: number) => String.fromCharCode(65 + index)
