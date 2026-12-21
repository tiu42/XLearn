import { ApiError, errorMessage } from '@/lib/problem'

import type { AuthoringExam } from './api'

export const isLocked = (exam: AuthoringExam) =>
  exam.state === 'ARCHIVED' || exam.attemptCount > 0

export const isConflict = (error: unknown) =>
  error instanceof ApiError && error.code === 'PRECONDITION_FAILED'

/** Shared texts name a course; here it is an exam. */
export const examError = (error: unknown) =>
  isConflict(error)
    ? 'Kỳ thi vừa được sửa ở nơi khác nên chưa lưu được. Tải bản mới nhất rồi sửa lại.'
    : errorMessage(error)
