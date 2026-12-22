import { keepPreviousData, queryOptions } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { components } from '@/lib/api-client/client'
import { fileNameOf, saveBlob } from '@/lib/download'
import { toApiError } from '@/lib/problem'

import { type ComplianceState, filterParams, type ReportSearch } from './search'

export type CourseOverview = components['schemas']['CourseOverview']
export type ComplianceReport = components['schemas']['ComplianceReport']
export type LearnerReport = components['schemas']['LearnerReport']

export const COMPLIANCE_PAGE_SIZE = 10

export const courseReportQuery = (courseId: string, search: ReportSearch) =>
  queryOptions({
    queryKey: ['reports', courseId, 'overview', filterParams(search)],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/reports/courses/{courseId}/overview', {
        params: { path: { courseId }, query: filterParams(search) },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    placeholderData: keepPreviousData,
  })

export const complianceQuery = (courseId: string, search: ReportSearch) => {
  const query = {
    departmentId: search.department,
    from: search.from,
    to: search.to,
    state: search.state ?? ('OVERDUE' satisfies ComplianceState),
    page: search.page ?? 1,
    pageSize: COMPLIANCE_PAGE_SIZE,
  }
  return queryOptions({
    queryKey: ['reports', courseId, 'compliance', query],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/reports/courses/{courseId}/compliance', {
        params: { path: { courseId }, query },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    placeholderData: keepPreviousData,
  })
}

export const learnerReportQuery = (courseId: string, userId: string) =>
  queryOptions({
    queryKey: ['reports', courseId, 'learner', userId],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET(
        '/reports/courses/{courseId}/learners/{userId}',
        { params: { path: { courseId, userId } }, signal },
      )
      if (!data) throw toApiError(response, error)
      return data
    },
  })

/** UC-21 step 5: the overview and every learner counted, with the filters on screen. */
export async function downloadCourseReport(courseId: string, search: ReportSearch) {
  const { data, error, response } = await api.GET('/reports/courses/{courseId}/export', {
    params: { path: { courseId }, query: filterParams(search) },
    parseAs: 'blob',
  })
  if (!data) throw toApiError(response, error)
  saveBlob(data as Blob, fileNameOf(response, 'bao-cao.xlsx'))
}

type LearnerFilters = {
  q?: string
  state?: 'ACTIVE' | 'COMPLETED' | 'OVERDUE' | 'REMOVED'
  departmentId?: string
  type?: 'SELF' | 'ASSIGNED'
}

/** The learners tab as a workbook, with its filters. */
export async function downloadCourseLearners(courseId: string, filters: LearnerFilters) {
  const { data, error, response } = await api.GET('/courses/{courseId}/learners/export', {
    params: { path: { courseId }, query: filters },
    parseAs: 'blob',
  })
  if (!data) throw toApiError(response, error)
  saveBlob(data as Blob, fileNameOf(response, 'nguoi-hoc.xlsx'))
}
