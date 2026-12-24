import { expect, test } from 'vitest'

import type { Outline, OutlineLesson } from './api'
import { removalEffects, removeLesson } from './draft'

const lesson = (id: string, values: Partial<OutlineLesson> = {}): OutlineLesson => ({
  id,
  title: id,
  type: 'TEXT',
  status: 'PUBLISHED',
  isRequired: true,
  estimatedMinutes: null,
  prerequisiteLessonId: null,
  contentState: 'READY',
  hasUnpublishedChanges: false,
  questionCount: null,
  slideCount: null,
  timeLimitMinutes: null,
  maxAttempts: null,
  hasLearners: false,
  ...values,
})

const outline = (lessons: OutlineLesson[]): Outline => ({
  courseId: 'c',
  courseTitle: 'Khóa',
  courseStatus: 'PUBLISHED',
  modules: [{ id: 'm', title: 'M', isDefault: false, lessons }],
  archivedLessons: [],
  etag: '"x"',
})

test('a lesson learners have goes only with the next publishing', () => {
  const base = outline([lesson('a', { hasLearners: true }), lesson('b', { status: 'DRAFT' })])
  expect(removalEffects(base, removeLesson(base, base, 'a'))).toEqual([
    'Bỏ 1 bài người học đang thấy: có hiệu lực khi khóa được xuất bản lại, trước đó khôi phục được ở cuối trang.',
  ])
  expect(removalEffects(base, removeLesson(base, base, 'b'))).toEqual([
    'Xóa 1 bài, không khôi phục được.',
  ])
})
