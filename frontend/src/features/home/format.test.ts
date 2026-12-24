import { describe, expect, it } from 'vitest'

import type { LearnerHome } from './api'
import { axisTop, callName, greeting, learnerSummary, nearDay } from './format'

describe('greeting', () => {
  it('uses the hour in Vietnam and the name one is called by', () => {
    expect(greeting('Nguyễn Minh Anh', new Date('2026-12-24T01:00:00Z'))).toBe(
      'Chào buổi sáng, Minh Anh',
    )
    expect(greeting('Lê Hà', new Date('2026-12-24T12:00:00Z'))).toBe('Chào buổi tối, Hà')
    expect(greeting('Lê Hà', new Date('2026-12-23T17:30:00Z'))).toBe('Chào buổi sáng, Hà')
    expect(callName('Nguyễn Thị Hằng')).toBe('Hằng')
    expect(callName('Nguyễn Văn Sơn')).toBe('Sơn')
    expect(callName('Admin')).toBe('Admin')
  })
})

describe('learnerSummary', () => {
  const home = { overdue: 0, dueSoon: 0, resume: null } as LearnerHome
  it('says the most pressing thing first', () => {
    expect(learnerSummary({ ...home, overdue: 1, dueSoon: 2 })).toBe(
      'Bạn có 1 khóa đã quá hạn và 2 khóa đến hạn trong 7 ngày tới.',
    )
    expect(learnerSummary({ ...home, dueSoon: 2 })).toBe('Bạn có 2 khóa đến hạn trong 7 ngày tới.')
    expect(learnerSummary(home)).toBe('Bạn không còn khóa nào phải học.')
  })
})

describe('nearDay', () => {
  it('names today and tomorrow', () => {
    const now = new Date('2026-12-24T18:00:00Z') // already the 25th in Vietnam
    expect(nearDay('2026-12-25', now)).toBe('Hôm nay')
    expect(nearDay('2026-12-26', now)).toBe('Ngày mai')
  })
})

describe('axisTop', () => {
  it('leaves room and halves to a whole number', () => {
    expect([0, 1, 3, 9, 41, 100, 684].map(axisTop)).toEqual([2, 2, 6, 10, 50, 100, 1000])
  })
})
