import type { AuthoringExam, AuthoringExamState, CandidateState, ExamIssue } from './api'

export const STATE_LABEL: Record<AuthoringExamState, string> = {
  DRAFT: 'Bản nháp',
  UPCOMING: 'Sắp mở',
  ONGOING: 'Đang mở',
  ENDED: 'Đã đóng',
  ARCHIVED: 'Lưu trữ',
}

export const STATE_TONE = {
  DRAFT: 'warning',
  UPCOMING: 'neutral',
  ONGOING: 'success',
  ENDED: 'neutral',
  ARCHIVED: 'neutral',
} as const

export const CANDIDATE_LABEL: Record<CandidateState, string> = {
  PENDING_GRADING: 'Chờ chấm',
  IN_PROGRESS: 'Đang làm',
  GRADED: 'Đã chấm',
  NOT_STARTED: 'Chưa làm',
}

export const CANDIDATE_TONE = {
  PENDING_GRADING: 'warning',
  IN_PROGRESS: 'brand',
  GRADED: 'success',
  NOT_STARTED: 'neutral',
} as const

/** "78,5%" */
export const percent = (value: number) =>
  `${value.toLocaleString('vi-VN', { maximumFractionDigits: 1 })}%`

export type ExamTab = 'settings' | 'questions' | 'candidates'

/** What to put right before publishing, and where. */
export function issueText(
  issue: ExamIssue,
  exam: AuthoringExam,
): { text: string; tab: ExamTab } {
  const index = Number(issue.field.split('.')[1])
  switch (issue.code) {
    case 'NO_QUESTIONS':
      return { text: 'Đề chưa có câu hỏi nào.', tab: 'questions' }
    case 'QUESTION_NOT_USABLE':
      return {
        text: `Câu cố định ${index + 1} không còn được duyệt cho kỳ thi. Bỏ hoặc thay câu khác.`,
        tab: 'questions',
      }
    case 'NOT_ENOUGH_QUESTIONS': {
      const rule = exam.rules[index]
      return {
        text: rule
          ? `Topic “${rule.topicName}” thiếu ${rule.missing} câu để bốc.`
          : 'Ngân hàng không đủ câu để bốc.',
        tab: 'questions',
      }
    }
    case 'NO_POINTS':
      return { text: 'Tổng điểm của đề đang là 0.', tab: 'questions' }
    case 'NO_CANDIDATES':
      return { text: 'Chưa gán thí sinh nào.', tab: 'candidates' }
    case 'CLOSE_IN_PAST':
      return { text: 'Giờ đóng đã qua. Đặt lại thời gian.', tab: 'settings' }
  }
}
