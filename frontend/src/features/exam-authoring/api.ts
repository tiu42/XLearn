import {
  keepPreviousData,
  queryOptions,
  useMutation,
  useQueryClient,
  type QueryClient,
} from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { components, paths } from '@/lib/api-client/client'
import type { CoverChange } from '@/features/authoring/api'
import type { Bank } from '@/features/question-bank/api'
import { ApiError, toApiError } from '@/lib/problem'

type Schemas = components['schemas']
export type AuthoringExam = Schemas['AuthoringExam']
export type AuthoringExamRow = Schemas['AuthoringExamRow']
export type AuthoringExamsPage = Schemas['AuthoringExamsPage']
export type AuthoringExamState = AuthoringExam['state']
export type ExamInput = Schemas['ExamInput']
export type ExamPatch = Schemas['ExamPatch']
export type ExamQuestionsInput = Schemas['ExamQuestionsInput']
export type ExamAssigneesInput = Schemas['ExamAssigneesInput']
export type ExamIssue = AuthoringExam['issues'][number]
export type ExamPerson = Schemas['ExamPerson']
export type ExamCandidateRow = Schemas['ExamCandidateRow']
export type CandidateState = ExamCandidateRow['state']
export type ExamOverrideInput = Schemas['ExamOverrideInput']
export type GradingAttempt = Schemas['GradingAttempt']
export type GradingQuestion = GradingAttempt['questions'][number]
export type ExamsParams = NonNullable<paths['/authoring/exams']['get']['parameters']['query']>
export type CandidatesParams = NonNullable<
  paths['/exams/{examId}/attempts']['get']['parameters']['query']
>

/** The exam and the version it was read at, to send back when saving (If-Match). */
export type LoadedExam = { exam: AuthoringExam; etag: string }

export const PEOPLE_LIMIT = 20

const loaded = (exam: AuthoringExam, response: Response): LoadedExam => ({
  exam,
  etag: response.headers.get('ETag') ?? '',
})

const retry = (failures: number, error: Error) =>
  failures < 1 && !(error instanceof ApiError && error.status < 500)

export const authoringExamsQuery = (params: ExamsParams) =>
  queryOptions({
    queryKey: ['authoring', 'exams', params],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/authoring/exams', {
        params: { query: params },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    placeholderData: keepPreviousData,
  })

/** Read by the route before a page of the exam opens, never behind someone typing in it. */
export const authoringExamQuery = (examId: string) =>
  queryOptions({
    queryKey: ['authoring', 'exam', examId],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/authoring/exams/{examId}', {
        params: { path: { examId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return loaded(data, response)
    },
    gcTime: 60_000,
    refetchOnMount: false,
    retryOnMount: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    retry,
  })

/** The exam as it is now, so that a save does not meet a conflict. Never throws. */
export async function loadExam(queryClient: QueryClient, examId: string) {
  await queryClient.prefetchQuery({ ...authoringExamQuery(examId), staleTime: 2_000 })
}

/** Lists, and what learners see of the exam. */
function refreshLists(queryClient: QueryClient) {
  for (const queryKey of [
    ['authoring', 'exams'],
    ['authoring', 'exam-candidates'],
    ['me', 'exams'],
    ['exams'],
  ]) {
    void queryClient.invalidateQueries({ queryKey })
  }
  // A course names its exams, and shows how many of its learners are done.
  void queryClient.invalidateQueries({ queryKey: ['authoring', 'course'], refetchType: 'none' })
}

function remember(queryClient: QueryClient, next: LoadedExam) {
  queryClient.setQueryData(authoringExamQuery(next.exam.id).queryKey, next)
  refreshLists(queryClient)
}

async function saveCover(examId: string, cover: File | null): Promise<LoadedExam> {
  const params = { path: { examId } }
  const { data, error, response } = cover
    ? await api.PUT('/exams/{examId}/cover', {
        params,
        // The file itself is the body; the generated type for binary is string.
        body: cover as unknown as string,
        bodySerializer: (body) => body,
        headers: { 'Content-Type': cover.type },
      })
    : await api.DELETE('/exams/{examId}/cover', { params })
  if (!data) throw toApiError(response, error)
  return loaded(data, response)
}

/** The draft, then its cover: the image needs an exam to belong to. */
export function useCreateExam() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async ({
      input,
      cover,
    }: {
      input: ExamInput
      cover: File | null
    }): Promise<LoadedExam & { coverFailed: boolean }> => {
      const { data, error, response } = await api.POST('/exams', { body: input })
      if (!data) throw toApiError(response, error)
      const created = loaded(data, response)
      if (!cover) return { ...created, coverFailed: false }
      try {
        return { ...(await saveCover(data.id, cover)), coverFailed: false }
      } catch {
        // The exam exists by now: failing here would make the user create it twice.
        return { ...created, coverFailed: true }
      }
    },
    onSuccess: ({ exam, etag }) => remember(queryClient, { exam, etag }),
  })
}

/** One button for the settings and the cover: the settings first, as they can be refused (412).
 * `coverError`: the settings were saved but not the cover. */
export function useSaveSettings(examId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async ({
      settings,
      cover,
      etag,
    }: {
      settings: ExamPatch
      cover: CoverChange
      etag: string
    }): Promise<LoadedExam & { coverError: Error | null }> => {
      let saved: LoadedExam | null = null
      if (Object.keys(settings).length > 0) {
        const { data, error, response } = await api.PATCH('/exams/{examId}', {
          params: { path: { examId }, header: { 'If-Match': etag } },
          body: settings,
        })
        if (!data) throw toApiError(response, error)
        saved = loaded(data, response)
      }
      if (saved && cover === undefined) return { ...saved, coverError: null }
      try {
        return { ...(await saveCover(examId, cover ?? null)), coverError: null }
      } catch (error) {
        if (!saved) throw error
        return { ...saved, coverError: error as Error }
      }
    },
    onSuccess: ({ exam, etag, coverError }) => {
      // A new version starts the page again, which would lose the image still to save.
      if (coverError) refreshLists(queryClient)
      else remember(queryClient, { exam, etag })
    },
  })
}

/** Who writes and grades a standalone exam, one of them its owner (22/12/2026). */
export function useSetExamInstructors(examId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async ({
      etag,
      ...input
    }: components['schemas']['InstructorsInput'] & { etag: string }): Promise<LoadedExam> => {
      const { data, error, response } = await api.PUT('/exams/{examId}/instructors', {
        params: { path: { examId }, header: { 'If-Match': etag } },
        body: input,
      })
      if (!data) throw toApiError(response, error)
      return loaded(data, response)
    },
    onSuccess: (next) => remember(queryClient, next),
  })
}

export type ExamChange =
  | { questions: ExamQuestionsInput }
  | { assignees: ExamAssigneesInput }

/** The paper or the candidates of an exam; each is saved whole. */
export function useSaveExam(examId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async ({ etag, ...change }: ExamChange & { etag: string }): Promise<LoadedExam> => {
      const params = { path: { examId }, header: { 'If-Match': etag } }
      const { data, error, response } =
        'questions' in change
          ? await api.PUT('/exams/{examId}/questions', { params, body: change.questions })
          : await api.PUT('/exams/{examId}/assignees', { params, body: change.assignees })
      if (!data) throw toApiError(response, error)
      return loaded(data, response)
    },
    onSuccess: (next) => remember(queryClient, next),
  })
}

export type ExamAction =
  | 'publish'
  | 'open'
  | 'close'
  | 'archive'
  | 'unarchive'
  | 'publishResults'
  | 'delete'

/** Resolves to the exam as it is now, or null once deleted. */
export function useExamAction(examId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (action: ExamAction): Promise<LoadedExam | null> => {
      const init = { params: { path: { examId } } }
      if (action === 'delete') {
        const { error, response } = await api.DELETE('/exams/{examId}', init)
        if (!response.ok) throw toApiError(response, error)
        return null
      }
      const send = {
        publish: () => api.POST('/exams/{examId}/publish', init),
        open: () => api.POST('/exams/{examId}/open', init),
        close: () => api.POST('/exams/{examId}/close', init),
        archive: () => api.POST('/exams/{examId}/archive', init),
        unarchive: () => api.POST('/exams/{examId}/unarchive', init),
        publishResults: () => api.POST('/exams/{examId}/results/publish', init),
      }[action]
      const { data, error, response } = await send()
      if (!data) throw toApiError(response, error)
      return loaded(data, response)
    },
    onSuccess: (next) => (next ? remember(queryClient, next) : refreshLists(queryClient)),
  })
}

// ---------- Paper and candidates

/** Where the exam's questions are: its course's bank, or its own without a course. */
export const examBank = (exam: Pick<AuthoringExam, 'id' | 'course'>): Bank =>
  exam.course ? { kind: 'course', id: exam.course.id } : { kind: 'exam', id: exam.id }

export const questionSourcesQuery = (examId: string) =>
  queryOptions({
    queryKey: ['authoring', 'exam-sources', examId],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/exams/{examId}/question-sources', {
        params: { path: { examId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data.items
    },
    retry,
  })

export const examPeopleQuery = (q: string) =>
  queryOptions({
    queryKey: ['authoring', 'exam-people', q],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/exam-candidates/search', {
        params: { query: { q } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data.items
    },
    enabled: q !== '',
    placeholderData: keepPreviousData,
  })

// ---------- Safe Exam Browser

/** Without a file the server makes one; with one it is checked and kept. */
export function useSetSebConfig(examId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (file: File | null): Promise<LoadedExam> => {
      const params = { path: { examId } }
      const { data, error, response } = file
        ? await api.PUT('/exams/{examId}/seb-config', {
            params,
            // The file itself is the body; the generated type for binary is string.
            body: file as unknown as string,
            bodySerializer: (body) => body,
            headers: { 'Content-Type': 'application/seb' },
          })
        : await api.POST('/exams/{examId}/seb-config', { params })
      if (!data) throw toApiError(response, error)
      return loaded(data, response)
    },
    onSuccess: (next) => remember(queryClient, next),
  })
}

/** Through the API client, which adds the Bearer token; then saved by the browser. */
export async function downloadSebConfig(examId: string): Promise<void> {
  const { data, error, response } = await api.GET('/exams/{examId}/seb-config', {
    params: { path: { examId } },
    parseAs: 'blob',
  })
  if (!data) throw toApiError(response, error)
  const url = URL.createObjectURL(data as unknown as Blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `ky-thi-${examId}.seb`
  document.body.append(link)
  link.click()
  link.remove()
  // After the click has started the download.
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

// ---------- Attempts and grading

export const examCandidatesQuery = (examId: string, params: CandidatesParams) =>
  queryOptions({
    queryKey: ['authoring', 'exam-candidates', examId, params],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/exams/{examId}/attempts', {
        params: { path: { examId }, query: params },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    placeholderData: keepPreviousData,
    retry,
  })

export const gradingAttemptQuery = (attemptId: string) =>
  queryOptions({
    queryKey: ['authoring', 'exam-attempt', attemptId],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/authoring/exam-attempts/{attemptId}', {
        params: { path: { attemptId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    retry,
  })

/** The exam's own numbers (answers waiting) are read again when its pages open. */
export function useGradeAnswer(attemptId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async ({
      position,
      ...body
    }: {
      position: number
      score: number
      reason: string | null
    }) => {
      const { data, error, response } = await api.PUT(
        '/exam-attempts/{attemptId}/answers/{position}/grade',
        { params: { path: { attemptId, position } }, body },
      )
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: (attempt) => {
      queryClient.setQueryData(gradingAttemptQuery(attemptId).queryKey, attempt)
      refreshLists(queryClient)
      void queryClient.invalidateQueries({
        queryKey: authoringExamQuery(attempt.examId).queryKey,
        refetchType: 'none',
      })
    },
  })
}

export function useSetOverride(examId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (body: ExamOverrideInput) => {
      const { data, error, response } = await api.PUT('/exams/{examId}/overrides', {
        params: { path: { examId } },
        body,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: () => refreshLists(queryClient),
  })
}

// ---------- Regrading after a question was edited (UC-20 6b)

export type RegradeCandidate = Schemas['RegradeCandidate']

export const regradeCandidatesQuery = (examId: string) =>
  queryOptions({
    queryKey: ['authoring', 'exam-regrade', examId],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/exams/{examId}/regrade-candidates', {
        params: { path: { examId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    retry,
  })

export function useRegrade(examId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (questionId: string) => {
      const { data, error, response } = await api.POST(
        '/exams/{examId}/questions/{questionId}/regrade',
        { params: { path: { examId, questionId } } },
      )
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: () => {
      refreshLists(queryClient)
      void queryClient.invalidateQueries({ queryKey: ['authoring', 'exam-regrade', examId] })
      void queryClient.invalidateQueries({ queryKey: ['authoring', 'exam-attempt'] })
    },
  })
}
