import { z } from 'zod'

import { optionalParam } from '@/lib/search-params'

/** /teach/courses/{id}/report?department= */
export type ReportSearch = { department?: string }

const department = optionalParam(z.uuid())

export function parseReportSearch(search: Record<string, unknown>): ReportSearch {
  return { department: department(search.department) }
}
