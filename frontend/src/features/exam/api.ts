import { keepPreviousData, queryOptions, useMutation, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { components, paths } from '@/lib/api-client/client'
import { ApiError, toApiError } from '@/lib/problem'

export type MyExamRow = components['schemas']['MyExamRow']
export type ExamState = components['schemas']['ExamState']
export type MyExamsParams = NonNullable<paths['/me/exams']['get']['parameters']['query']>

export const myExamsQuery = (params: MyExamsParams) =>
  queryOptions({
    queryKey: ['me', 'exams', params],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/me/exams', {
        params: { query: params },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    placeholderData: keepPreviousData,
  })

export type ExamLearnerView = components['schemas']['ExamLearnerView']
export type MyExamAttempt = components['schemas']['MyExamAttempt']

/** Neither retried nor kept stale: a 404 or SEB_REQUIRED answer does not change on retry. */
export const examDetailQuery = (examId: string) =>
  queryOptions({
    queryKey: ['exams', examId],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/exams/{examId}', {
        params: { path: { examId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 1,
  })

/** The exam's title when the API refuses it outside Safe Exam Browser (UC-10 3b), else null. */
export function sebRequiredTitle(error: unknown): string | null {
  if (!(error instanceof ApiError) || error.code !== 'SEB_REQUIRED') return null
  const title = (error.problem as { examTitle?: unknown } | null)?.examTitle
  return typeof title === 'string' ? title : ''
}

// ---------- Taking an exam (UC-11)

export type ExamAttemptView = components['schemas']['ExamAttemptView']
export type ExamAttemptQuestion = components['schemas']['ExamAttemptQuestion']
export type ExamResult = components['schemas']['ExamResult']

const noRetryOn4xx = (failures: number, error: Error) =>
  failures < 1 && !(error instanceof ApiError && error.status < 500)

/** What starting or finishing an attempt changes: the detail and the list. */
function useRefreshExam(examId: string) {
  const queryClient = useQueryClient()
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ['exams', examId] }),
      queryClient.invalidateQueries({ queryKey: ['me', 'exams'] }),
    ])
}

/** UC-11 steps 1–3: a new attempt, or the one in progress. */
export function useStartExamAttempt(examId: string) {
  const queryClient = useQueryClient()
  const refresh = useRefreshExam(examId)
  return useMutation({
    mutationFn: async () => {
      const { data, error, response } = await api.POST('/exams/{examId}/attempts', {
        params: { path: { examId } },
      })
      if (!data) throw toApiError(response, error)
      return { ...data, receivedAt: Date.now() }
    },
    // The attempt page opens on what came back, without asking again.
    onSuccess: (attempt) => queryClient.setQueryData(examAttemptQuery(attempt.id).queryKey, attempt),
    onSettled: refresh,
  })
}

/** Read once per visit: the page keeps the answers from then on. */
export const examAttemptQuery = (attemptId: string) =>
  queryOptions({
    queryKey: ['exam-attempt', attemptId],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/exam-attempts/{attemptId}', {
        params: { path: { attemptId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return { ...data, receivedAt: Date.now() }
    },
    gcTime: 0,
    staleTime: Infinity,
    retry: noRetryOn4xx,
  })

export async function saveExamAnswer(
  attemptId: string,
  position: number,
  body: components['schemas']['ExamAnswerInput'],
): Promise<string> {
  const { data, error, response } = await api.PUT(
    '/exam-attempts/{attemptId}/answers/{position}',
    { params: { path: { attemptId, position } }, body },
  )
  if (!data) throw toApiError(response, error)
  return data.savedAt
}

/** UC-11 steps 5–6. Also used when the time is up: the server then submits it itself. */
export function useSubmitExamAttempt(examId: string) {
  const refresh = useRefreshExam(examId)
  return useMutation({
    mutationFn: async (attemptId: string) => {
      const { data, error, response } = await api.POST('/exam-attempts/{attemptId}/submit', {
        params: { path: { attemptId } },
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSettled: refresh,
  })
}

// ---------- Results (UC-12)

export type ExamAttemptResult = components['schemas']['ExamAttemptResult']
export type ExamReviewBlockedReason = NonNullable<ExamAttemptResult['reviewBlockedReason']>

/** SCR-L12: the result of one attempt and, if the instructor allows it, its review. */
export const examReviewQuery = (attemptId: string) =>
  queryOptions({
    queryKey: ['exam-attempt', attemptId, 'review'],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/exam-attempts/{attemptId}/review', {
        params: { path: { attemptId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    retry: noRetryOn4xx,
  })
