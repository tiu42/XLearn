import { describe, expect, it } from 'vitest'

import { filterParams, parseReportSearch } from './search'

describe('report search', () => {
  it('keeps valid filters', () => {
    const search = parseReportSearch({
      tab: 'compliance',
      department: '0193b6a0-0000-7000-8000-000000000001',
      type: 'ASSIGNED',
      from: '2026-12-01',
      to: '2026-12-22',
      state: 'COMPLETED',
      page: '3',
    })
    expect(search).toEqual({
      tab: 'compliance',
      department: '0193b6a0-0000-7000-8000-000000000001',
      type: 'ASSIGNED',
      from: '2026-12-01',
      to: '2026-12-22',
      state: 'COMPLETED',
      page: 3,
    })
    expect(filterParams(search)).toEqual({
      departmentId: '0193b6a0-0000-7000-8000-000000000001',
      type: 'ASSIGNED',
      from: '2026-12-01',
      to: '2026-12-22',
    })
  })

  it('drops what a hand-edited URL gets wrong', () => {
    expect(
      parseReportSearch({ tab: 'other', department: 'x', type: 'ALL', from: '22/12/2026', page: '1' }),
    ).toEqual({
      tab: undefined,
      department: undefined,
      type: undefined,
      from: undefined,
      to: undefined,
      state: undefined,
      page: undefined,
    })
  })
})
