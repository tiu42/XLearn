import type { components } from '@/lib/api-client/client'

import type { AuthoringLesson, LessonPatch } from '../api'

export type Checkpoint = components['schemas']['AuthoringCheckpoint']
export type QuestionContent = components['schemas']['CheckpointContent']
export type AskedType = QuestionContent['type']

export const TYPE_LABEL: Record<AskedType, string> = {
  SINGLE: '1 đáp án',
  MULTI: 'Nhiều đáp án',
  TRUE_FALSE: 'Đúng / Sai',
}

export const MIN_GAP_MS = 10_000
export const MAX_CHECKPOINTS = 100

export const inOrder = (items: Checkpoint[]) => [...items].sort((a, b) => a.atMs - b.atMs)

/** As the server takes it: the text of a question only where it is not the one of the bank. */
export function toInput(items: Checkpoint[]): NonNullable<LessonPatch['checkpoints']> {
  return items.map(({ id, atMs, showExplanation, allowSkip, questionId, question, isEdited }) => ({
    id,
    atMs,
    showExplanation,
    allowSkip,
    questionId,
    question: isEdited ? question : null,
  }))
}

export const isSameList = (a: Checkpoint[], b: Checkpoint[]) =>
  JSON.stringify(toInput(a)) === JSON.stringify(toInput(b))

/** The length of the video, or null while there is none to place questions in. */
export function videoLength({ video }: AuthoringLesson): number | null {
  return video?.status === 'READY' && video.durationMs ? video.durationMs : null
}

/** "05:46" or "1:05:46" in milliseconds; null for anything else. */
export function parseTime(text: string): number | null {
  const match = /^(?:(\d{1,2}):)?(\d{1,3}):([0-5]\d)$/.exec(text.trim())
  if (!match) return null
  const [, hours, minutes, seconds] = match
  if (hours !== undefined && Number(minutes) > 59) return null
  return (Number(hours ?? 0) * 3600 + Number(minutes) * 60 + Number(seconds)) * 1000
}

export type TimeProblem = { kind: 'outside' } | { kind: 'close'; toMs: number }

/** What is wrong with a checkpoint at that time, next to the others. */
export function timeProblem(
  atMs: number,
  others: Checkpoint[],
  durationMs: number | null,
): TimeProblem | null {
  if (durationMs !== null && atMs >= durationMs) return { kind: 'outside' }
  const near = others.find((other) => Math.abs(other.atMs - atMs) < MIN_GAP_MS)
  return near ? { kind: 'close', toMs: near.atMs } : null
}

/** The problems of the list, by checkpoint. */
export function timeProblems(
  items: Checkpoint[],
  durationMs: number | null,
): Map<string, TimeProblem> {
  const found = new Map<string, TimeProblem>()
  for (const item of items) {
    const problem = timeProblem(
      item.atMs,
      items.filter((other) => other.id !== item.id),
      durationMs,
    )
    if (problem) found.set(item.id, problem)
  }
  return found
}
