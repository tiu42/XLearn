import { z } from 'zod'

import type { AuthoringLesson, LessonPatch } from './api'

/** The settings; the text is kept by the editor. Fields hold text while being typed. */
export const lessonSchema = z.object({
  title: z
    .string()
    .trim()
    .min(1, 'Nhập tên bài học.')
    .max(250, 'Tên bài học tối đa 250 ký tự.'),
  estimatedMinutes: z
    .string()
    .trim()
    .refine(
      (v) => v === '' || (/^\d+$/.test(v) && Number(v) >= 1 && Number(v) <= 10_000),
      'Nhập số phút, từ 1 đến 10.000.',
    ),
  prerequisiteLessonId: z.string(),
  isRequired: z.boolean(),
  allowSeekForward: z.boolean(),
})

export type LessonValues = z.infer<typeof lessonSchema>

export function toValues(lesson: AuthoringLesson): LessonValues {
  return {
    title: lesson.title,
    estimatedMinutes: lesson.estimatedMinutes?.toString() ?? '',
    prerequisiteLessonId: lesson.prerequisiteLessonId ?? '',
    isRequired: lesson.isRequired,
    allowSeekForward: lesson.allowSeekForward,
  }
}

/** Only what differs from the saved lesson. */
export function toPatch(lesson: AuthoringLesson, values: LessonValues): LessonPatch {
  const patch: LessonPatch = {}
  const minutes = values.estimatedMinutes ? Number(values.estimatedMinutes) : null
  const needed = values.prerequisiteLessonId || null
  if (values.title !== lesson.title) patch.title = values.title
  if (minutes !== lesson.estimatedMinutes) patch.estimatedMinutes = minutes
  if (needed !== lesson.prerequisiteLessonId) patch.prerequisiteLessonId = needed
  if (values.isRequired !== lesson.isRequired) patch.isRequired = values.isRequired
  if (values.allowSeekForward !== lesson.allowSeekForward) {
    patch.allowSeekForward = values.allowSeekForward // only shown for videos
  }
  return patch
}
