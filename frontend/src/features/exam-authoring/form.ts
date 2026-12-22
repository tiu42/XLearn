import type { UseFormReturn } from 'react-hook-form'
import { z } from 'zod'

import { ApiError } from '@/lib/problem'
import { fromVnInput, toVnInput } from '@/lib/vn-time'

import type { AuthoringExam, ExamPatch } from './api'

/** "1,5" is how decimals are written here. NaN when it is no number. */
export const toNumber = (text: string) =>
  /^\d+([.,]\d{1,2})?$/.test(text.trim()) ? Number(text.trim().replace(',', '.')) : Number.NaN

const whole = (min: number, max: number, message: string) =>
  z
    .string()
    .trim()
    .refine((v) => /^\d+$/.test(v) && Number(v) >= min && Number(v) <= max, message)

const KEY = /^[0-9A-Fa-f]{64}$/

/** Browser Exam Keys, one per line. */
export const keysOf = (text: string) => [
  ...new Set(
    text
      .split(/[\s,;]+/)
      .filter(Boolean)
      .map((key) => key.toLowerCase()),
  ),
]

/** Fields hold text while being typed; `toSettings` turns them into what the API takes. */
export const examSchema = z
  .object({
    title: z
      .string()
      .trim()
      .min(3, 'Tên kỳ thi cần ít nhất 3 ký tự.')
      .max(250, 'Tên kỳ thi tối đa 250 ký tự.'),
    /** Only while creating. */
    courseId: z.string(),
    description: z.string().trim().max(5000, 'Hướng dẫn tối đa 5.000 ký tự.'),
    openAt: z.string(),
    closeAt: z.string(),
    durationMinutes: whole(1, 600, 'Nhập số phút, từ 1 đến 600.'),
    maxAttempts: whole(1, 10, 'Nhập số lần làm, từ 1 đến 10.'),
    gradingMethod: z.enum(['HIGHEST', 'LAST']),
    passScorePct: z
      .string()
      .refine((v) => toNumber(v) >= 0 && toNumber(v) <= 100, 'Nhập phần trăm, từ 0 đến 100.'),
    shuffleQuestions: z.boolean(),
    shuffleOptions: z.boolean(),
    publishOnSubmit: z.boolean(),
    reviewMode: z.enum(['NEVER', 'IMMEDIATE', 'AFTER_CLOSE']),
    reviewShowCorrectness: z.boolean(),
    reviewShowAnswer: z.boolean(),
    reviewShowExplanation: z.boolean(),
    issuesCertificate: z.boolean(),
    /** Months; empty for no expiry. */
    certificateValidityMonths: z
      .string()
      .trim()
      .refine(
        (v) => v === '' || (/^\d+$/.test(v) && Number(v) >= 1 && Number(v) <= 120),
        'Nhập số tháng, từ 1 đến 120.',
      ),
    requireSeb: z.boolean(),
    sebQuitUrl: z
      .string()
      .trim()
      .max(500, 'Địa chỉ tối đa 500 ký tự.')
      .regex(/^(https?:\/\/\S+)?$/, 'Nhập địa chỉ bắt đầu bằng http:// hoặc https://.'),
    sebBrowserExamKeys: z
      .string()
      .refine((v) => keysOf(v).every((key) => KEY.test(key)), 'Mỗi khóa gồm 64 ký tự 0–9, a–f.')
      .refine((v) => keysOf(v).length <= 20, 'Tối đa 20 khóa.'),
  })
  .refine(
    (v) => {
      const [open, close] = [fromVnInput(v.openAt), fromVnInput(v.closeAt)]
      return !open || !close || close > open
    },
    { path: ['closeAt'], message: 'Giờ đóng phải sau giờ mở.' },
  )

export type ExamValues = z.infer<typeof examSchema>

export const EMPTY_EXAM: ExamValues = {
  title: '',
  courseId: '',
  description: '',
  openAt: '',
  closeAt: '',
  durationMinutes: '45',
  maxAttempts: '1',
  gradingMethod: 'HIGHEST',
  passScorePct: '70',
  shuffleQuestions: true,
  shuffleOptions: true,
  publishOnSubmit: false,
  reviewMode: 'NEVER',
  reviewShowCorrectness: true,
  reviewShowAnswer: true,
  reviewShowExplanation: true,
  issuesCertificate: false,
  certificateValidityMonths: '',
  requireSeb: false,
  sebQuitUrl: '',
  sebBrowserExamKeys: '',
}

export function toValues(exam: AuthoringExam): ExamValues {
  return {
    title: exam.title,
    courseId: exam.course?.id ?? '',
    description: exam.description ?? '',
    openAt: toVnInput(exam.openAt),
    closeAt: toVnInput(exam.closeAt),
    durationMinutes: String(exam.durationMinutes),
    maxAttempts: String(exam.maxAttempts),
    gradingMethod: exam.gradingMethod,
    passScorePct: String(exam.passScorePct).replace('.', ','),
    shuffleQuestions: exam.shuffleQuestions,
    shuffleOptions: exam.shuffleOptions,
    publishOnSubmit: exam.publishOnSubmit,
    reviewMode: exam.reviewMode,
    reviewShowCorrectness: exam.reviewShowCorrectness,
    reviewShowAnswer: exam.reviewShowAnswer,
    reviewShowExplanation: exam.reviewShowExplanation,
    issuesCertificate: exam.issuesCertificate,
    certificateValidityMonths: exam.certificateValidityMonths?.toString() ?? '',
    requireSeb: exam.requireSeb,
    sebQuitUrl: exam.sebQuitUrl ?? '',
    sebBrowserExamKeys: exam.sebBrowserExamKeys.join('\n'),
  }
}

export function toSettings(values: ExamValues) {
  return {
    title: values.title,
    description: values.description || null,
    openAt: fromVnInput(values.openAt),
    closeAt: fromVnInput(values.closeAt),
    durationMinutes: Number(values.durationMinutes),
    maxAttempts: Number(values.maxAttempts),
    gradingMethod: values.gradingMethod,
    passScorePct: toNumber(values.passScorePct),
    shuffleQuestions: values.shuffleQuestions,
    shuffleOptions: values.shuffleOptions,
    publishOnSubmit: values.publishOnSubmit,
    reviewMode: values.reviewMode,
    reviewShowCorrectness: values.reviewShowCorrectness,
    reviewShowAnswer: values.reviewShowAnswer,
    reviewShowExplanation: values.reviewShowExplanation,
    issuesCertificate: values.issuesCertificate,
    certificateValidityMonths:
      values.issuesCertificate && values.certificateValidityMonths
        ? Number(values.certificateValidityMonths)
        : null,
    requireSeb: values.requireSeb,
    sebQuitUrl: values.sebQuitUrl || null,
    sebBrowserExamKeys: keysOf(values.sebBrowserExamKeys),
  } satisfies ExamPatch
}

/**
 * Only what differs from the exam as last read. Times are compared as typed: the field holds no
 * seconds, and opening by hand leaves some.
 */
export function toPatch(exam: AuthoringExam, values: ExamValues): ExamPatch {
  const before = toSettings(toValues(exam))
  const changed = Object.entries(toSettings(values)).filter(
    ([key, value]) => JSON.stringify(value) !== JSON.stringify(before[key as keyof typeof before]),
  )
  return Object.fromEntries(changed) as ExamPatch
}

export function showServerErrors(form: UseFormReturn<ExamValues>, error: Error) {
  if (error instanceof ApiError && error.fieldErrors('closeAt').length > 0) {
    form.setError('closeAt', { message: 'Giờ đóng phải sau giờ mở.' }, { shouldFocus: true })
  }
}
