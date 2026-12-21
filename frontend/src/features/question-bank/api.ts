import {
  keepPreviousData,
  queryOptions,
  useMutation,
  useQueryClient,
  type QueryClient,
} from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { components, paths } from '@/lib/api-client/client'
import { ApiError, toApiError } from '@/lib/problem'

import type { QuestionsSearch } from './search'

export type Topic = components['schemas']['Topic']
export type QuestionRow = components['schemas']['QuestionRow']
export type QuestionDetail = components['schemas']['QuestionDetail']
export type QuestionContent = components['schemas']['QuestionContent']
export type QuestionInput = components['schemas']['QuestionInput']
export type QuestionPatch = components['schemas']['QuestionPatch']
export type QuestionType = components['schemas']['QuestionType']
export type QuestionStatus = components['schemas']['QuestionStatus']
export type Difficulty = components['schemas']['QuestionDifficulty']
export type Usage = components['schemas']['QuestionUsage']
export type Source = components['schemas']['QuestionSource']
export type ImportRow = components['schemas']['QuestionImportRow']
export type ImportResult = components['schemas']['QuestionImportResult']
export type QuestionsParams = NonNullable<
  paths['/courses/{courseId}/questions']['get']['parameters']['query']
>

/** The question and the version it was read at, to send back when saving (If-Match). */
export type LoadedQuestion = { question: QuestionDetail; etag: string }

export const QUESTIONS_PAGE_SIZE = 20

const loaded = (question: QuestionDetail, response: Response): LoadedQuestion => ({
  question,
  etag: response.headers.get('ETag') ?? '',
})

const retry = (failures: number, error: Error) =>
  failures < 1 && !(error instanceof ApiError && error.status < 500)

export const topicsQuery = (courseId: string) =>
  queryOptions({
    queryKey: ['authoring', 'bank', courseId, 'topics'],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/courses/{courseId}/topics', {
        params: { path: { courseId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    retry,
  })

export const questionsParams = (search: QuestionsSearch, cursor?: string): QuestionsParams => ({
  q: search.q,
  topicId: search.topic,
  type: search.type,
  difficulty: search.difficulty,
  status: search.status,
  source: search.source,
  usage: search.usage,
  limit: QUESTIONS_PAGE_SIZE,
  cursor,
})

export const questionsQuery = (courseId: string, params: QuestionsParams) =>
  queryOptions({
    queryKey: ['authoring', 'bank', courseId, 'questions', params],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/courses/{courseId}/questions', {
        params: { path: { courseId }, query: params },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    placeholderData: keepPreviousData,
    retry,
  })

/** Never read again behind the back of someone typing in the form. */
export const questionQuery = (questionId: string) =>
  queryOptions({
    queryKey: ['authoring', 'question', questionId],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/questions/{questionId}', {
        params: { path: { questionId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return loaded(data, response)
    },
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    retry,
  })

export const versionsQuery = (questionId: string, versionNo: number) =>
  queryOptions({
    queryKey: ['authoring', 'question-versions', questionId, versionNo],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/questions/{questionId}/versions', {
        params: { path: { questionId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    retry,
  })

/** What the list opens with. Never throws: the page shows what failed. */
export async function loadQuestions(
  queryClient: QueryClient,
  courseId: string,
  search: QuestionsSearch,
) {
  await Promise.all([
    queryClient.prefetchQuery(topicsQuery(courseId)),
    queryClient.prefetchQuery(questionsQuery(courseId, questionsParams(search))),
  ])
}

/** Every place that lists questions of the course. */
function useRefresh(courseId: string) {
  const queryClient = useQueryClient()
  return () => {
    void queryClient.invalidateQueries({ queryKey: ['authoring', 'bank', courseId] })
    void queryClient.invalidateQueries({
      queryKey: ['authoring', 'checkpoint-questions', courseId],
    })
  }
}

export function useSaveTopic(courseId: string) {
  return useMutation({
    mutationFn: async ({ id, name }: { id: string | null; name: string }): Promise<Topic> => {
      const { data, error, response } = id
        ? await api.PATCH('/topics/{topicId}', {
            params: { path: { topicId: id } },
            body: { name },
          })
        : await api.POST('/courses/{courseId}/topics', {
            params: { path: { courseId } },
            body: { name },
          })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: useRefresh(courseId),
  })
}

export function useDeleteTopic(courseId: string) {
  return useMutation({
    mutationFn: async (topicId: string) => {
      const { error, response } = await api.DELETE('/topics/{topicId}', {
        params: { path: { topicId } },
      })
      if (!response.ok) throw toApiError(response, error)
    },
    // Also when refused: the counts were then out of date.
    onSettled: useRefresh(courseId),
  })
}

export function useCreateQuestion(courseId: string) {
  return useMutation({
    mutationFn: async (input: QuestionInput): Promise<QuestionDetail> => {
      const { data, error, response } = await api.POST('/courses/{courseId}/questions', {
        params: { path: { courseId } },
        body: input,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: useRefresh(courseId),
  })
}

export function useSaveQuestion(question: QuestionDetail) {
  return useMutation({
    mutationFn: async ({ patch, etag }: { patch: QuestionPatch; etag: string }) => {
      const { data, error, response } = await api.PATCH('/questions/{questionId}', {
        params: { path: { questionId: question.id }, header: { 'If-Match': etag } },
        body: patch,
      })
      if (!data) throw toApiError(response, error)
      return loaded(data, response)
    },
    onSuccess: useRefresh(question.courseId),
  })
}

export function useSetStatus(question: QuestionDetail) {
  return useMutation({
    mutationFn: async (status: components['schemas']['QuestionStatusInput']['status']) => {
      const { data, error, response } = await api.PUT('/questions/{questionId}/status', {
        params: { path: { questionId: question.id } },
        body: { status },
      })
      if (!data) throw toApiError(response, error)
      return loaded(data, response)
    },
    onSuccess: useRefresh(question.courseId),
  })
}

type ImportInput = components['schemas']['QuestionImportInput']

/** What the server makes of each row; writes nothing. */
export function useCheckImport(courseId: string) {
  return useMutation({
    mutationFn: async (rows: ImportRow[]): Promise<ImportResult> => {
      const { data, error, response } = await api.POST(
        '/courses/{courseId}/question-imports/preview',
        { params: { path: { courseId } }, body: { rows } },
      )
      if (!data) throw toApiError(response, error)
      return data
    },
  })
}

export function useImport(courseId: string) {
  return useMutation({
    mutationFn: async (input: ImportInput): Promise<ImportResult> => {
      const { data, error, response } = await api.POST('/courses/{courseId}/question-imports', {
        params: { path: { courseId } },
        body: input,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: useRefresh(courseId),
  })
}
