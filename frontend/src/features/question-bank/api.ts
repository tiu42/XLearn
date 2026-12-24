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

/** Whose questions: a course's, or the own bank of an exam without a course. An exam of a course
 * shares its course's bank, and is then given as that course. */
export type Bank = { kind: 'course' | 'exam'; id: string }

export const bankOf = (q: { courseId: string | null; examId: string | null }): Bank =>
  q.examId ? { kind: 'exam', id: q.examId } : { kind: 'course', id: q.courseId ?? '' }

/** An exam's own bank holds questions for exams only. */
export const examOnly = (bank: Bank) => bank.kind === 'exam'

const bankKey = (bank: Bank) => ['authoring', 'bank', bank.kind, bank.id] as const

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
/** Where questions are being chosen for. */
export type QuestionPlace = components['schemas']['QuestionPlace']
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

export const topicsQuery = (bank: Bank) =>
  queryOptions({
    queryKey: [...bankKey(bank), 'topics'],
    queryFn: async ({ signal }) => {
      const { data, error, response } =
        bank.kind === 'course'
          ? await api.GET('/courses/{courseId}/topics', {
              params: { path: { courseId: bank.id } },
              signal,
            })
          : await api.GET('/exams/{examId}/bank/topics', {
              params: { path: { examId: bank.id } },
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

export const questionsQuery = (bank: Bank, params: QuestionsParams) =>
  queryOptions({
    queryKey: [...bankKey(bank), 'questions', params],
    queryFn: async ({ signal }) => {
      const { data, error, response } =
        bank.kind === 'course'
          ? await api.GET('/courses/{courseId}/questions', {
              params: { path: { courseId: bank.id }, query: params },
              signal,
            })
          : await api.GET('/exams/{examId}/bank/questions', {
              params: { path: { examId: bank.id }, query: params },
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
  bank: Bank,
  search: QuestionsSearch,
) {
  await Promise.all([
    queryClient.prefetchQuery(topicsQuery(bank)),
    queryClient.prefetchQuery(questionsQuery(bank, questionsParams(search))),
  ])
}

/** Every place that lists questions of the bank. */
function useRefresh(bank: Bank) {
  const queryClient = useQueryClient()
  return () => {
    void queryClient.invalidateQueries({ queryKey: bankKey(bank) })
    // What exams can draw, and whether their questions are still usable.
    void queryClient.invalidateQueries({ queryKey: ['authoring', 'exam-sources'] })
    void queryClient.invalidateQueries({ queryKey: ['authoring', 'exam'] })
  }
}

export function useCreateTopic(bank: Bank) {
  return useMutation({
    mutationFn: async (name: string): Promise<Topic> => {
      const { data, error, response } =
        bank.kind === 'course'
          ? await api.POST('/courses/{courseId}/topics', {
              params: { path: { courseId: bank.id } },
              body: { name },
            })
          : await api.POST('/exams/{examId}/bank/topics', {
              params: { path: { examId: bank.id } },
              body: { name },
            })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: useRefresh(bank),
  })
}

/** The name shows in quizzes and exams too: open lessons are read again when next shown. */
export function useRenameTopic(bank: Bank) {
  const refresh = useRefresh(bank)
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, name }: { id: string; name: string }): Promise<Topic> => {
      const { data, error, response } = await api.PATCH('/topics/{topicId}', {
        params: { path: { topicId: id } },
        body: { name },
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: () => {
      refresh()
      void queryClient.invalidateQueries({ queryKey: ['authoring', 'lesson'] })
    },
  })
}

export function useDeleteTopic(bank: Bank) {
  return useMutation({
    mutationFn: async (id: string) => {
      const { error, response } = await api.DELETE('/topics/{topicId}', {
        params: { path: { topicId: id } },
      })
      if (!response.ok) throw toApiError(response, error)
    },
    onSuccess: useRefresh(bank),
  })
}

export function useCreateQuestion(bank: Bank) {
  return useMutation({
    mutationFn: async (input: QuestionInput): Promise<QuestionDetail> => {
      const { data, error, response } =
        bank.kind === 'course'
          ? await api.POST('/courses/{courseId}/questions', {
              params: { path: { courseId: bank.id } },
              body: input,
            })
          : await api.POST('/exams/{examId}/bank/questions', {
              params: { path: { examId: bank.id } },
              body: input,
            })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: useRefresh(bank),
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
    onSuccess: useRefresh(bankOf(question)),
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
    onSuccess: useRefresh(bankOf(question)),
  })
}

type ImportInput = components['schemas']['QuestionImportInput']

/** What the server makes of each row; writes nothing. */
export function useCheckImport(bank: Bank) {
  return useMutation({
    mutationFn: async (rows: ImportRow[]): Promise<ImportResult> => {
      const { data, error, response } =
        bank.kind === 'course'
          ? await api.POST('/courses/{courseId}/question-imports/preview', {
              params: { path: { courseId: bank.id } },
              body: { rows },
            })
          : await api.POST('/exams/{examId}/bank/question-imports/preview', {
              params: { path: { examId: bank.id } },
              body: { rows },
            })
      if (!data) throw toApiError(response, error)
      return data
    },
  })
}

export function useImport(bank: Bank) {
  return useMutation({
    mutationFn: async (input: ImportInput): Promise<ImportResult> => {
      const { data, error, response } =
        bank.kind === 'course'
          ? await api.POST('/courses/{courseId}/question-imports', {
              params: { path: { courseId: bank.id } },
              body: input,
            })
          : await api.POST('/exams/{examId}/bank/question-imports', {
              params: { path: { examId: bank.id } },
              body: input,
            })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: useRefresh(bank),
  })
}
