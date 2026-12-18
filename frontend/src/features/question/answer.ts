/** Question types and answers as the learner gives them (shared by quizzes, video, exams). */
export type QuestionType = 'SINGLE' | 'MULTI' | 'TRUE_FALSE' | 'FILL' | 'SHORT_TEXT'
export type Option = { key: string; text: string }
export type Answer = { selectedKeys?: string[] | null; textAnswer?: string | null }

export function answerHint(type: QuestionType): string {
  if (type === 'MULTI') return 'Chọn tất cả đáp án đúng'
  if (type === 'FILL' || type === 'SHORT_TEXT') return 'Điền đáp án'
  return 'Chọn 1 đáp án'
}

export function isAnswered(answer: Answer | null | undefined): boolean {
  return Boolean(answer?.selectedKeys?.length || answer?.textAnswer?.trim())
}
