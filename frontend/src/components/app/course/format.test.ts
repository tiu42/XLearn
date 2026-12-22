import { describe, expect, it } from 'vitest'

import { formatDay, formatDuration, formatInstructors, vnDay } from './format'

describe('course format', () => {
  it('writes durations as in Figma', () => {
    expect(formatDuration(45)).toBe('45 phút')
    expect(formatDuration(60)).toBe('1 giờ')
    expect(formatDuration(90)).toBe('1 giờ 30')
    expect(formatDuration(125)).toBe('2 giờ 05')
  })

  it('takes the calendar day in Vietnam, not UTC', () => {
    // 18:30 UTC is already the next day in Vietnam (UTC+7).
    expect(vnDay('2026-12-22T18:30:00Z')).toBe('2026-12-23')
    expect(vnDay('2026-12-22T16:59:59Z')).toBe('2026-12-22')
  })

  it('formats days with or without the year', () => {
    expect(formatDay('2025-03-09', true)).toBe('09/03/2025')
    expect(formatDay('2025-03-09', false)).toBe('09/03')
  })

  it('shortens instructor lists', () => {
    expect(formatInstructors([])).toBeNull()
    expect(formatInstructors(['Trần Quốc Huy'])).toBe('Trần Quốc Huy')
    expect(formatInstructors(['Trần Quốc Huy', 'A', 'B'])).toBe('Trần Quốc Huy +2')
  })
})
