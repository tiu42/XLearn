import { describe, expect, it } from 'vitest'

import { parseReportSearch } from './search'

describe('report search', () => {
  it('keeps a department and drops what a hand-edited or old URL has', () => {
    const department = '0193b6a0-0000-7000-8000-000000000001'
    expect(parseReportSearch({ department, tab: 'compliance' })).toEqual({ department })
    expect(parseReportSearch({ department: 'x' })).toEqual({ department: undefined })
  })
})
