import { ClipboardCheck, FileText, LayoutGrid, Play, type LucideIcon } from 'lucide-react'

import { formatDuration } from '@/components/app/course/format'

import type { CourseStatus } from '../api'
import type { LessonType, Outline, OutlineLesson } from './api'

export const LESSON_TYPES: Record<LessonType, { label: string; hint: string; Icon: LucideIcon }> = {
  VIDEO: { label: 'Video', hint: 'Video có câu hỏi giữa chừng', Icon: Play },
  TEXT: { label: 'Văn bản', hint: 'Bài đọc có tiêu đề, bảng, khung lưu ý', Icon: FileText },
  SLIDES: { label: 'Slide', hint: 'Trình chiếu từng trang', Icon: LayoutGrid },
  QUIZ: { label: 'Quiz', hint: 'Câu hỏi, điểm, thời gian, số lượt', Icon: ClipboardCheck },
}

/** "2.3" per lesson id: quizzes count too, unlike on the learner's page (Figma 335:14410). */
export function lessonNumbers(outline: Outline): Map<string, string> {
  return new Map(
    outline.modules.flatMap((module, m) =>
      module.lessons.map((lesson, i) => [lesson.id, `${m + 1}.${i + 1}`] as const),
    ),
  )
}

/** "Video · 6 phút · 2 câu hỏi giữa video", "Quiz · 10 câu · 20 phút · 3 lượt". */
export function lessonSummary(lesson: OutlineLesson): string {
  const minutes = lesson.estimatedMinutes ? formatDuration(lesson.estimatedMinutes) : null
  const missing = {
    EMPTY: { VIDEO: 'chưa có video', SLIDES: 'chưa có slide', TEXT: 'chưa có nội dung', QUIZ: null }[
      lesson.type
    ],
    PROCESSING: lesson.type === 'SLIDES' ? 'slide đang xử lý' : 'video đang xử lý',
    FAILED: lesson.type === 'SLIDES' ? 'tệp slide bị lỗi' : 'video bị lỗi',
    NO_QUESTIONS: 'chưa có câu hỏi',
    READY: null,
  }[lesson.contentState]
  const details = {
    VIDEO: [minutes, missing, lesson.questionCount && `${lesson.questionCount} câu hỏi giữa video`],
    SLIDES: [lesson.slideCount && `${lesson.slideCount} trang`, missing, minutes],
    QUIZ: [
      lesson.questionCount && `${lesson.questionCount} câu`,
      missing,
      lesson.timeLimitMinutes && `${lesson.timeLimitMinutes} phút`,
      lesson.maxAttempts && `${lesson.maxAttempts} lượt`,
    ],
    TEXT: [minutes, missing],
  }[lesson.type]
  return [LESSON_TYPES[lesson.type].label, ...details].filter(Boolean).join(' · ')
}

const NOT_READY = {
  EMPTY: 'Chưa có nội dung',
  PROCESSING: 'Đang xử lý',
  FAILED: 'Tệp lỗi',
  NO_QUESTIONS: 'Thiếu câu hỏi',
} as const

/** What is missing, else what learners do not see yet, else ready. */
export function lessonTag(lesson: OutlineLesson, course: CourseStatus) {
  if (lesson.contentState !== 'READY') {
    return { tone: 'warning', label: NOT_READY[lesson.contentState] } as const
  }
  if (course !== 'DRAFT' && lesson.status === 'DRAFT') {
    return { tone: 'neutral', label: 'Chưa xuất bản' } as const
  }
  if (course !== 'DRAFT' && lesson.hasUnpublishedChanges) {
    return { tone: 'neutral', label: 'Có thay đổi' } as const
  }
  return { tone: 'success', label: 'Sẵn sàng' } as const
}
