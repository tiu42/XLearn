import { z } from 'zod'

import { optionalParam } from '@/lib/search-params'

export type ReportTab = 'compliance'
export type ComplianceState = 'OVERDUE' | 'NOT_COMPLETED' | 'COMPLETED'

/** /teach/courses/{id}/report?tab=&department=&type=&from=&to=&state=&page= */
export type ReportSearch = {
  tab?: ReportTab
  department?: string
  type?: 'SELF' | 'ASSIGNED'
  from?: string
  to?: string
  state?: ComplianceState
  page?: number
}

const day = z.string().regex(/^\d{4}-\d{2}-\d{2}$/)
const tab = optionalParam(z.enum(['compliance']))
const department = optionalParam(z.uuid())
const type = optionalParam(z.enum(['SELF', 'ASSIGNED']))
const date = optionalParam(day)
const state = optionalParam(z.enum(['OVERDUE', 'NOT_COMPLETED', 'COMPLETED']))
const page = optionalParam(z.coerce.number().int().min(2).max(1000))

export function parseReportSearch(search: Record<string, unknown>): ReportSearch {
  return {
    tab: tab(search.tab),
    department: department(search.department),
    type: type(search.type),
    from: date(search.from),
    to: date(search.to),
    state: state(search.state),
    page: page(search.page),
  }
}

/** The filters of UC-21 step 3, as the API names them. */
export function filterParams(search: ReportSearch) {
  return {
    departmentId: search.department,
    type: search.type,
    from: search.from,
    to: search.to,
  }
}
