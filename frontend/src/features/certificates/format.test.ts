import { describe, expect, it } from 'vitest'

import { groupCode, normalizeCode, validityLabel } from './format'

describe('certificate codes', () => {
  it('groups a code by four, as printed', () => {
    expect(groupCode('ABCDEFGHJKLMNPQR')).toBe('ABCD-EFGH-JKLM-NPQR')
  })

  it('accepts what people type or paste', () => {
    expect(normalizeCode(' abcd-efgh jklm-npqr ')).toBe('ABCDEFGHJKLMNPQR')
  })
})

describe('validity line', () => {
  it('says when a certificate never expires', () => {
    expect(validityLabel({ state: 'ACTIVE', expiresAt: null })).toBe('Không thời hạn')
  })

  it('gives the last day in Vietnam', () => {
    // 23:59:59 in Vietnam, as renewing stores it.
    expect(validityLabel({ state: 'ACTIVE', expiresAt: '2031-05-20T16:59:59Z' })).toBe(
      'Hiệu lực đến 20/05/2031',
    )
    expect(validityLabel({ state: 'EXPIRED', expiresAt: '2020-01-01T03:00:00Z' })).toBe(
      'Hết hạn từ 01/01/2020',
    )
  })
})
