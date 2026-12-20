import { formatDuration } from '@/components/app/course/format'

import type { CourseDetail, LessonOutline } from '../api'

const TYPE_LABEL: Record<LessonOutline['type'], string> = {
  VIDEO: 'Video',
  TEXT: 'Bài đọc',
  SLIDES: 'Slide',
  QUIZ: 'Quiz',
}

export const COMPLETION_LABEL: Record<CourseDetail['completionRule'], string> = {
  ALL_LESSONS: 'Học hết bài bắt buộc',
  PASS_EXAM: 'Đạt kỳ thi cuối khóa',
  ALL_LESSONS_AND_EXAM: 'Học hết bài bắt buộc và đạt kỳ thi cuối khóa',
}

/** "Bài 7" or "Quiz" per lesson id. Lessons are numbered across modules; quizzes are not. */
export function lessonLabels(course: CourseDetail): Map<string, string> {
  let n = 0
  return new Map(
    course.modules
      .flatMap((module) => module.lessons)
      .map((lesson) => [lesson.id, lesson.type === 'QUIZ' ? 'Quiz' : `Bài ${++n}`]),
  )
}

/** "Video · 6 phút · 3 câu hỏi", "Quiz · 10 câu": a quiz shows its questions, not a
 *  duration; a video adds its in-video questions (Figma 325:14400). */
export function lessonMeta(lesson: LessonOutline): string {
  const size =
    lesson.type === 'QUIZ'
      ? lesson.questionCount
        ? `${lesson.questionCount} câu`
        : null
      : lesson.estimatedMinutes
        ? formatDuration(lesson.estimatedMinutes)
        : null
  const checkpoints =
    lesson.type === 'VIDEO' && lesson.questionCount ? `${lesson.questionCount} câu hỏi` : null
  return [
    TYPE_LABEL[lesson.type],
    size,
    checkpoints,
    lesson.isRequired ? null : 'Tùy chọn',
  ]
    .filter(Boolean)
    .join(' · ')
}

/** "11 bài học (gồm 1 quiz)": the same total as the course lists. */
export function lessonCountText(course: CourseDetail, unit = 'bài học'): string {
  const quizzes = course.quizCount ? ` (gồm ${course.quizCount} quiz)` : ''
  return `${course.lessonCount} ${unit}${quizzes}`
}

/** The enrollment that lets the learner study; null when not joined or removed. */
export function membership(course: CourseDetail) {
  return course.enrollment && course.enrollment.status !== 'REMOVED' ? course.enrollment : null
}

export function hasStarted(course: CourseDetail): boolean {
  return course.modules.some((module) =>
    module.lessons.some((l) => l.progressStatus && l.progressStatus !== 'NOT_STARTED'),
  )
}

/** Q-19: a short course has one default module, which learners do not see. */
export function isFlat(course: CourseDetail): boolean {
  return course.modules.length === 1 && course.modules[0].isDefault
}
