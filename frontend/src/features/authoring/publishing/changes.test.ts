import { expect, test } from 'vitest'

import { changeText, type PublishChange } from './changes'

const change = (values: Partial<PublishChange> & Pick<PublishChange, 'kind'>): PublishChange => ({
  title: 'Mật khẩu',
  lessonId: null,
  previousTitle: null,
  moduleTitle: null,
  previousModuleTitle: null,
  fields: [],
  learnerCount: null,
  ...values,
})

test('says what learners will see', () => {
  expect(changeText(change({ kind: 'LESSON_REMOVED', learnerCount: 42 }))).toBe(
    'Xóa bài “Mật khẩu” (42 người đã học)',
  )
  expect(changeText(change({ kind: 'LESSON_REMOVED', learnerCount: 0 }))).toBe(
    'Xóa bài “Mật khẩu”',
  )
  expect(changeText(change({ kind: 'LESSON_MOVED' }))).toBe('Đổi vị trí bài “Mật khẩu”')
  expect(
    changeText(change({ kind: 'LESSON_MOVED', moduleTitle: 'Một', previousModuleTitle: 'Hai' })),
  ).toBe('Chuyển bài “Mật khẩu” từ chương “Hai” sang “Một”')
  expect(changeText(change({ kind: 'COURSE_INFO', fields: ['title', 'coverImageId'] }))).toBe(
    'Sửa thông tin khóa: tên khóa, ảnh bìa',
  )
})
