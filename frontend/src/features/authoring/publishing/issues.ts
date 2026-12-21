import type { PublishIssue } from './api'

type Text = { title: string; hint: string }

/** Where the button of an issue leads. */
export type IssueTarget = 'lesson' | 'bank' | 'info' | 'none'

const processing = (issue: PublishIssue) =>
  issue.processingPct
    ? `Đã xử lý ${issue.processingPct}%. Chờ xử lý xong rồi xuất bản.`
    : 'Chờ xử lý xong rồi xuất bản.'

const TEXTS: Record<PublishIssue['code'], (issue: PublishIssue) => Text> = {
  NO_REQUIRED_LESSON: () => ({
    title: 'Khóa chưa có bài bắt buộc',
    hint: 'Thêm ít nhất 1 bài học và đặt là bắt buộc.',
  }),
  FINAL_EXAM_MISSING: () => ({
    title: 'Chưa chọn kỳ thi cuối khóa',
    hint: 'Điều kiện hoàn thành cần một kỳ thi. Chọn kỳ thi hoặc đổi điều kiện.',
  }),
  TEXT_EMPTY: () => ({ title: 'Chưa có nội dung', hint: 'Soạn văn bản cho bài.' }),
  VIDEO_MISSING: () => ({ title: 'Chưa có video', hint: 'Tải video lên.' }),
  VIDEO_PROCESSING: (issue) => ({ title: 'Video chưa xử lý xong', hint: processing(issue) }),
  VIDEO_FAILED: () => ({ title: 'Video bị lỗi', hint: 'Tải video khác lên.' }),
  CHECKPOINT_OUT_OF_RANGE: () => ({
    title: 'Có mốc câu hỏi nằm ngoài video',
    hint: 'Dời hoặc xóa mốc nằm sau khi video kết thúc.',
  }),
  CHECKPOINT_QUESTION_UNUSABLE: () => ({
    title: 'Có câu hỏi giữa video không dùng được',
    hint: 'Chọn câu khác, hoặc duyệt lại câu đó trong ngân hàng.',
  }),
  SLIDES_MISSING: () => ({ title: 'Chưa có slide', hint: 'Tải tệp PDF hoặc PPTX lên.' }),
  SLIDES_PROCESSING: (issue) => ({ title: 'Slide chưa xử lý xong', hint: processing(issue) }),
  SLIDES_FAILED: () => ({ title: 'Tệp slide bị lỗi', hint: 'Tải tệp khác lên.' }),
  QUIZ_NO_QUESTIONS: () => ({ title: 'Quiz chưa có câu hỏi', hint: 'Thêm ít nhất 1 câu hỏi.' }),
  QUIZ_QUESTION_UNUSABLE: () => ({
    title: 'Quiz có câu hỏi không dùng được',
    hint: 'Bỏ câu đó khỏi quiz, hoặc duyệt lại trong ngân hàng.',
  }),
  QUIZ_TOPIC_SHORT: (issue) => ({
    title: 'Topic thiếu câu Đã duyệt',
    hint: `“${issue.topicName}” cần ${issue.needed} câu, hiện có ${issue.available}.`,
  }),
  QUIZ_PASS_SCORE_TOO_HIGH: () => ({
    title: 'Điểm đạt cao hơn tổng điểm',
    hint: 'Giảm điểm đạt hoặc thêm câu hỏi.',
  }),
}

export const issueText = (issue: PublishIssue): Text => TEXTS[issue.code](issue)

export function issueTarget(issue: PublishIssue): IssueTarget {
  if (issue.code === 'QUIZ_TOPIC_SHORT') return 'bank'
  if (issue.code === 'FINAL_EXAM_MISSING') return 'info'
  return issue.lessonId ? 'lesson' : 'none'
}
