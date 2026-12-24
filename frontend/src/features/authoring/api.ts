import {
  keepPreviousData,
  queryOptions,
  useMutation,
  useQueryClient,
  type QueryClient,
} from '@tanstack/react-query'

import { categoriesQuery } from '@/features/catalog/api'
import { api } from '@/lib/api'
import type { components, paths } from '@/lib/api-client/client'
import { ApiError, toApiError } from '@/lib/problem'

export type AuthoringCourse = components['schemas']['AuthoringCourse']
export type AuthoringCourseRow = components['schemas']['AuthoringCourseRow']
export type AuthoringCoursesPage = components['schemas']['AuthoringCoursesPage']
export type CourseInput = components['schemas']['CourseInput']
export type CoursePatch = components['schemas']['CoursePatch']
export type CourseStatus = components['schemas']['CourseStatus']
export type AuthoringInstructor = components['schemas']['AuthoringInstructor']
export type DuplicateInput = components['schemas']['CourseDuplicateInput']
export type InstructorsInput = components['schemas']['InstructorsInput']
export type LessonPreview = components['schemas']['LessonPreview']
export type Department = components['schemas']['Department']
export type AuthoringCoursesParams = NonNullable<
  paths['/authoring/courses']['get']['parameters']['query']
>

/** The course and the version it was read at, to send back when saving (If-Match). */
export type LoadedCourse = { course: AuthoringCourse; etag: string }

function loaded(course: AuthoringCourse, response: Response): LoadedCourse {
  return { course, etag: response.headers.get('ETag') ?? '' }
}

export const authoringCoursesQuery = (params: AuthoringCoursesParams) =>
  queryOptions({
    queryKey: ['authoring', 'courses', params],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/authoring/courses', {
        params: { query: params },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    placeholderData: keepPreviousData,
  })

async function readCourse(courseId: string, signal?: AbortSignal): Promise<LoadedCourse> {
  const { data, error, response } = await api.GET('/authoring/courses/{courseId}', {
    params: { path: { courseId } },
    signal,
  })
  if (!data) throw toApiError(response, error)
  return loaded(data, response)
}

/** For an open form after publishing: past the cache, new data there would start it again. */
export const readCourseAgain = (courseId: string) => readCourse(courseId)

/** Read by the route before the form opens, and never behind the back of someone typing in it. */
export const authoringCourseQuery = (courseId: string) =>
  queryOptions({
    queryKey: ['authoring', 'course', courseId],
    queryFn: ({ signal }) => readCourse(courseId, signal),
    gcTime: 60_000,
    refetchOnMount: false,
    retryOnMount: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    retry: (failures, error) =>
      failures < 1 && !(error instanceof ApiError && error.status < 500),
  })

/**
 * Before the form opens: the course as it is now (a hover just before counts), so that a save does
 * not meet a conflict. Leaves an open form alone: new data would start it again. Never throws.
 */
export async function loadCourseForm(queryClient: QueryClient, courseId: string) {
  const options = authoringCourseQuery(courseId)
  if (queryClient.getQueryCache().find({ queryKey: options.queryKey })?.isActive()) return
  await Promise.all([
    queryClient.prefetchQuery({ ...options, staleTime: 5_000 }),
    queryClient.prefetchQuery(categoriesQuery),
  ])
}

/** Closed ones too: a course may still name one. */
export const departmentsQuery = queryOptions({
  queryKey: ['departments'],
  queryFn: async () => {
    const { data, error, response } = await api.GET('/departments', {
      params: { query: { includeInactive: true } },
    })
    if (!data) throw toApiError(response, error)
    return data
  },
  staleTime: 5 * 60_000,
})

/** The lists, and what learners see of the course. An open form keeps what it has. */
export function refreshLists(queryClient: QueryClient) {
  for (const queryKey of [
    ['authoring', 'courses'],
    ['authoring', 'course-summary'],
    ['catalog'],
    ['course'],
    ['me', 'enrollments'],
  ]) {
    void queryClient.invalidateQueries({ queryKey })
  }
  void queryClient.invalidateQueries({ queryKey: ['authoring', 'course'], refetchType: 'none' })
}

export async function uploadCover(courseId: string, file: File): Promise<LoadedCourse> {
  const { data, error, response } = await api.PUT('/courses/{courseId}/cover', {
    params: { path: { courseId } },
    // The file itself is the body; the generated type for binary is string.
    body: file as unknown as string,
    bodySerializer: (body) => body,
    headers: { 'Content-Type': file.type },
  })
  if (!data) throw toApiError(response, error)
  return loaded(data, response)
}

export type CreatedCourse = { course: AuthoringCourse; coverFailed: boolean }

/** The draft, then its cover: the image needs a course to belong to. */
export function useCreateCourse() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async ({
      input,
      cover,
    }: {
      input: CourseInput
      cover: File | null
    }): Promise<CreatedCourse> => {
      const { data, error, response } = await api.POST('/courses', { body: input })
      if (!data) throw toApiError(response, error)
      if (!cover) return { course: data, coverFailed: false }
      try {
        return { course: (await uploadCover(data.id, cover)).course, coverFailed: false }
      } catch {
        // The course exists by now: failing here would make the user create it twice.
        return { course: data, coverFailed: true }
      }
    },
    onSuccess: () => refreshLists(queryClient),
  })
}

async function patchCourse(
  courseId: string,
  patch: CoursePatch,
  etag: string,
): Promise<LoadedCourse> {
  const { data, error, response } = await api.PATCH('/courses/{courseId}', {
    params: { path: { courseId }, header: { 'If-Match': etag } },
    body: patch,
  })
  if (!data) throw toApiError(response, error)
  return loaded(data, response)
}

async function removeCover(courseId: string): Promise<LoadedCourse> {
  const { data, error, response } = await api.DELETE('/courses/{courseId}/cover', {
    params: { path: { courseId } },
  })
  if (!data) throw toApiError(response, error)
  return loaded(data, response)
}

/** A new image, `null` to take the cover away, undefined to leave it. */
export type CoverChange = File | null | undefined

export type SavedCourse = LoadedCourse & {
  /** The fields were saved but not the cover. */
  coverError: Error | null
}

/** One button for the fields and the cover: the fields first, as they can be refused (412). */
export function useSaveCourse(courseId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async ({
      patch,
      etag,
      cover,
    }: {
      patch: CoursePatch
      etag: string
      cover: CoverChange
    }): Promise<SavedCourse> => {
      const saveCover = () =>
        cover ? uploadCover(courseId, cover) : removeCover(courseId)
      if (Object.keys(patch).length === 0) return { ...(await saveCover()), coverError: null }
      const saved = await patchCourse(courseId, patch, etag)
      if (cover === undefined) return { ...saved, coverError: null }
      try {
        return { ...(await saveCover()), coverError: null }
      } catch (error) {
        return { ...saved, coverError: error as Error }
      }
    },
    onSuccess: () => refreshLists(queryClient),
  })
}

/** UC-15 step 5: the learner's page, whatever the status of the course. */
export const coursePreviewQuery = (courseId: string) =>
  queryOptions({
    queryKey: ['authoring', 'preview', courseId],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/authoring/courses/{courseId}/preview', {
        params: { path: { courseId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    retry: (failures, error) =>
      failures < 1 && !(error instanceof ApiError && error.status < 500),
  })

/** UC-15 step 5: any lesson of the course, drafts too. */
export const lessonPreviewQuery = (lessonId: string) =>
  queryOptions({
    queryKey: ['authoring', 'lesson-preview', lessonId],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/authoring/lessons/{lessonId}/preview', {
        params: { path: { lessonId } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    // Reading again would restart the video: its address changes each time.
    staleTime: Infinity,
    gcTime: 0,
    retry: (failures, error) =>
      failures < 1 && !(error instanceof ApiError && error.status < 500),
  })

/** UC-15 1b. Resolves to the new draft. */
export function useDuplicateCourse(courseId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (input: DuplicateInput): Promise<AuthoringCourse> => {
      const { data, error, response } = await api.POST('/courses/{courseId}/duplicate', {
        params: { path: { courseId } },
        body: input,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
    onSuccess: () => refreshLists(queryClient),
  })
}

/** People who may teach a course. */
export const instructorsQuery = (q: string) =>
  queryOptions({
    queryKey: ['instructors', q],
    queryFn: async ({ signal }) => {
      const { data, error, response } = await api.GET('/instructors', {
        params: { query: { q: q || undefined, limit: 20 } },
        signal,
      })
      if (!data) throw toApiError(response, error)
      return data
    },
  })

export function useSetInstructors(courseId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async ({
      instructors,
      etag,
    }: InstructorsInput & { etag: string }): Promise<LoadedCourse> => {
      const { data, error, response } = await api.PUT('/courses/{courseId}/instructors', {
        params: { path: { courseId }, header: { 'If-Match': etag } },
        body: { instructors },
      })
      if (!data) throw toApiError(response, error)
      return loaded(data, response)
    },
    onSuccess: () => refreshLists(queryClient),
  })
}

export type CourseAction = 'archive' | 'unarchive' | 'delete'

/** Resolves to the course as it is now, or null once deleted. */
export function useCourseAction(courseId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (action: CourseAction): Promise<LoadedCourse | null> => {
      const params = { path: { courseId } }
      if (action === 'delete') {
        const { error, response } = await api.DELETE('/courses/{courseId}', { params })
        if (!response.ok) throw toApiError(response, error)
        return null
      }
      const { data, error, response } =
        action === 'archive'
          ? await api.POST('/courses/{courseId}/archive', { params })
          : await api.POST('/courses/{courseId}/unarchive', { params })
      if (!data) throw toApiError(response, error)
      return loaded(data, response)
    },
    // Also when refused: the list was then out of date.
    onSettled: () => refreshLists(queryClient),
  })
}
