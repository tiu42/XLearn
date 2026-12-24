import { keepPreviousData, queryOptions, type QueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { components } from '@/lib/api-client/client'
import { courseSummaryQuery } from '@/features/learners/api'
import { fileNameOf, saveBlob } from '@/lib/download'
import { toApiError } from '@/lib/problem'

import type { ReportSearch } from './search'

export type CourseReport = components['schemas']['CourseReport']
export type LearnerReport = components['schemas']['LearnerReport']

export const courseReportQuery = (courseId: string, search: ReportSearch) =>
  queryOptions({
    queryKey: ['reports', courseId, 'overview', search.department],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/reports/courses/{courseId}/overview', {
        params: { path: { courseId }, query: { departmentId: search.department } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    placeholderData: keepPreviousData,
  })

/** Never fails: the page shows what went wrong. */
export async function loadReport(queryClient: QueryClient, courseId: string, search: ReportSearch) {
  await Promise.all([
    queryClient.prefetchQuery(courseSummaryQuery(courseId)),
    queryClient.prefetchQuery(courseReportQuery(courseId, search)),
  ])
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

/** UC-21 step 5: every learner counted, the lessons and the topics, with the filter on screen. */
export async function downloadCourseReport(courseId: string, search: ReportSearch) {
  const { data, error, response } = await api.GET('/reports/courses/{courseId}/export', {
    params: { path: { courseId }, query: { departmentId: search.department } },
    parseAs: 'blob',
  })
  if (!data) throw toApiError(response, error)
  saveBlob(data as Blob, fileNameOf(response, 'bao-cao.xlsx'))
}
