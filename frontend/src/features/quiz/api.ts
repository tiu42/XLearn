import { queryOptions, useMutation, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { components } from '@/lib/api-client/client'
import { ApiError, toApiError } from '@/lib/problem'

export type QuizIntro = components['schemas']['QuizIntro']
export type QuizAttempt = components['schemas']['QuizAttempt']
export type QuizAttemptQuestion = components['schemas']['QuizAttemptQuestion']
export type QuizAttemptRow = components['schemas']['QuizAttemptRow']
export type QuizAttemptResult = components['schemas']['QuizAttemptResult']
export type ReviewQuestion = components['schemas']['ReviewQuestion']
export type QuizResponse = components['schemas']['QuizResponse']
export type GradingMethod = components['schemas']['GradingMethod']

const noRetryOn4xx = (failures: number, error: Error) =>
  failures < 1 && !(error instanceof ApiError && error.status < 500)

/** Always fresh: attempts, deadlines and the grade change while the learner is away. */
export const quizIntroQuery = (lessonId: string) =>
  queryOptions({
    queryKey: ['quiz-intro', lessonId],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/lessons/{lessonId}/quiz/intro', {
        params: { path: { lessonId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    staleTime: 0,
    retry: noRetryOn4xx,
  })

/** Read once per visit: the page keeps the answers from then on. */
export const quizAttemptQuery = (attemptId: string) =>
  queryOptions({
    queryKey: ['quiz-attempt', attemptId],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/quiz-attempts/{attemptId}', {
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

export const quizReviewQuery = (attemptId: string) =>
  queryOptions({
    queryKey: ['quiz-review', attemptId],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/quiz-attempts/{attemptId}/review', {
        params: { path: { attemptId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    retry: noRetryOn4xx,
  })

export async function saveAnswer(
  attemptId: string,
  position: number,
  body: components['schemas']['QuizAnswerInput'],
): Promise<string> {
  const { data, error, response } = await api.PUT(
    '/quiz-attempts/{attemptId}/questions/{position}',
    { params: { path: { attemptId, position } }, body },
  )
  if (!data) throw toApiError(response, error)
  return data.savedAt
}

/** What a finished attempt changes: the intro, the outline's ticks, the course progress. */
function useRefreshAfterQuiz(lessonId: string, slug: string) {
  const queryClient = useQueryClient()
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ['quiz-intro', lessonId] }),
      queryClient.invalidateQueries({ queryKey: ['course', slug] }),
      queryClient.invalidateQueries({ queryKey: ['me', 'enrollments'] }),
    ])
}

/** UC-08 step 2: a new attempt, or the one in progress. */
export function useStartAttempt(lessonId: string, slug: string) {
  const refresh = useRefreshAfterQuiz(lessonId, slug)
  return useMutation({
    mutationFn: async () => {
      const { data, error, response } = await api.POST('/lessons/{lessonId}/quiz/attempts', {
        params: { path: { lessonId } },
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSettled: refresh,
  })
}

/** UC-08 steps 4–6. Also used when the time is up: the server then submits it itself. */
export function useSubmitAttempt(lessonId: string, slug: string) {
  const queryClient = useQueryClient()
  const refresh = useRefreshAfterQuiz(lessonId, slug)
  return useMutation({
    mutationFn: async (attemptId: string) => {
      const { data, error, response } = await api.POST('/quiz-attempts/{attemptId}/submit', {
        params: { path: { attemptId } },
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: (result) => queryClient.setQueryData(['quiz-review', result.attempt.id], result),
    onSettled: refresh,
  })
}
