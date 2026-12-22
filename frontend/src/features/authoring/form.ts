import type { UseFormReturn } from 'react-hook-form'
import { z } from 'zod'

import type { CourseDetail } from '@/features/catalog/api'
import { ApiError, errorMessage } from '@/lib/problem'

import type { AuthoringCourse, CourseInput, CoursePatch } from './api'

/** Fields hold text while being typed; `toInput` turns them into what the API takes. */
export const courseSchema = z
  .object({
    title: z
      .string()
      .trim()
      .min(3, 'Tên khóa học cần ít nhất 3 ký tự.')
      .max(250, 'Tên khóa học tối đa 250 ký tự.'),
    code: z
      .string()
      .trim()
      .regex(
        /^$|^[A-Za-z0-9][A-Za-z0-9-]{1,19}$/,
        'Mã gồm 2–20 chữ cái không dấu, chữ số hoặc dấu gạch ngang.',
      ),
    categoryId: z.string().min(1, 'Chọn danh mục.'),
    level: z.enum(['BASIC', 'INTERMEDIATE', 'ADVANCED']),
    shortDescription: z.string().trim().max(300, 'Mô tả ngắn tối đa 300 ký tự.'),
    description: z.string().trim().max(20_000, 'Mô tả chi tiết tối đa 20.000 ký tự.'),
    estimatedMinutes: z
      .string()
      .trim()
      .refine(
        (v) => v === '' || (/^\d+$/.test(v) && Number(v) >= 1 && Number(v) <= 100_000),
        'Nhập số phút, từ 1 đến 100.000.',
      ),
    completionRule: z.enum(['ALL_LESSONS', 'PASS_EXAM', 'ALL_LESSONS_AND_EXAM']),
    finalExamId: z.string(),
    selfEnrollEnabled: z.boolean(),
    selfEnrollScope: z.enum(['COMPANY', 'DEPARTMENTS']),
    departmentIds: z.array(z.string()),
    issuesCertificate: z.boolean(),
    /** Months; empty for no expiry. */
    certificateValidityMonths: z.string(),
  })
  .refine((v) => v.completionRule === 'ALL_LESSONS' || v.finalExamId, {
    path: ['finalExamId'],
    message: 'Chọn kỳ thi cuối khóa.',
  })
  .refine(
    (v) =>
      !v.selfEnrollEnabled || v.selfEnrollScope === 'COMPANY' || v.departmentIds.length > 0,
    { path: ['departmentIds'], message: 'Chọn ít nhất một phòng ban.' },
  )

export type CourseValues = z.infer<typeof courseSchema>

/** Refusals about one field, shown under it (the page shows the general message). */
const FIELD_ERRORS: Partial<Record<keyof CourseValues, string>> = {
  categoryId: 'Danh mục này không còn, chọn danh mục khác.',
  finalExamId: 'Kỳ thi này không còn thuộc khóa, chọn kỳ thi khác.',
  departmentIds: 'Có phòng ban không còn tồn tại, chọn lại.',
}

export function showServerErrors(form: UseFormReturn<CourseValues>, error: Error) {
  if (!(error instanceof ApiError)) return
  if (error.code === 'COURSE_CODE_TAKEN') {
    form.setError('code', { message: errorMessage(error) }, { shouldFocus: true })
  }
  for (const [field, message] of Object.entries(FIELD_ERRORS)) {
    if (error.fieldErrors(field).length > 0) {
      form.setError(field as keyof CourseValues, { message })
    }
  }
}

export const EMPTY_COURSE: CourseValues = {
  title: '',
  code: '',
  categoryId: '',
  level: 'BASIC',
  shortDescription: '',
  description: '',
  estimatedMinutes: '',
  completionRule: 'ALL_LESSONS',
  finalExamId: '',
  selfEnrollEnabled: false,
  selfEnrollScope: 'COMPANY',
  departmentIds: [],
  issuesCertificate: false,
  certificateValidityMonths: '',
}

export function toValues(course: AuthoringCourse): CourseValues {
  return {
    title: course.title,
    code: course.code,
    categoryId: course.categoryId,
    level: course.level,
    shortDescription: course.shortDescription ?? '',
    description: course.description ?? '',
    estimatedMinutes: course.estimatedMinutes?.toString() ?? '',
    completionRule: course.completionRule,
    finalExamId: course.finalExamId ?? '',
    selfEnrollEnabled: course.selfEnrollEnabled,
    selfEnrollScope: course.selfEnrollScope,
    departmentIds: course.departmentIds,
    issuesCertificate: course.issuesCertificate,
    certificateValidityMonths: course.certificateValidityMonths?.toString() ?? '',
  }
}

export function toInput(values: CourseValues): CourseInput {
  const byDepartment = values.selfEnrollScope === 'DEPARTMENTS'
  return {
    title: values.title,
    // Left empty the system gives one, or the course keeps its own.
    ...(values.code ? { code: values.code.toUpperCase() } : {}),
    categoryId: values.categoryId,
    level: values.level,
    shortDescription: values.shortDescription || null,
    description: values.description || null,
    estimatedMinutes: values.estimatedMinutes ? Number(values.estimatedMinutes) : null,
    completionRule: values.completionRule,
    finalExamId: values.completionRule === 'ALL_LESSONS' ? null : values.finalExamId,
    selfEnrollEnabled: values.selfEnrollEnabled,
    selfEnrollScope: values.selfEnrollScope,
    departmentIds: byDepartment ? [...values.departmentIds].sort() : [],
    issuesCertificate: values.issuesCertificate,
    certificateValidityMonths:
      values.issuesCertificate && values.certificateValidityMonths
        ? Number(values.certificateValidityMonths)
        : null,
  }
}

/** The learner's page for what the form holds, valid or not; the rest comes from `base`. */
export function toPreview(
  values: CourseValues,
  base: Pick<
    CourseDetail,
    | 'id'
    | 'slug'
    | 'publishedAt'
    | 'lessonCount'
    | 'quizCount'
    | 'modules'
    | 'enrollment'
    | 'instructors'
    | 'attachments'
  >,
  coverUrl: string | null,
): CourseDetail {
  const minutes = Number(values.estimatedMinutes)
  return {
    ...base,
    title: values.title.trim() || 'Chưa có tên khóa học',
    shortDescription: values.shortDescription.trim() || null,
    description: values.description.trim() || null,
    coverUrl,
    level: values.level,
    estimatedMinutes: Number.isInteger(minutes) && minutes > 0 ? minutes : null,
    selfEnrollEnabled: values.selfEnrollEnabled,
    selfEnrollScope: values.selfEnrollScope,
    canSelfEnroll: values.selfEnrollEnabled,
    completionRule: values.completionRule,
    issuesCertificate: values.issuesCertificate,
    certificateValidityMonths:
      values.issuesCertificate && values.certificateValidityMonths
        ? Number(values.certificateValidityMonths)
        : null,
  }
}

/** Only what differs from the course as last read. */
export function toPatch(course: AuthoringCourse, values: CourseValues): CoursePatch {
  const before = toInput(toValues(course))
  const after = toInput(values)
  const changed = Object.entries(after).filter(
    ([key, value]) => JSON.stringify(value) !== JSON.stringify(before[key as keyof CourseInput]),
  )
  return Object.fromEntries(changed) as CoursePatch
}
