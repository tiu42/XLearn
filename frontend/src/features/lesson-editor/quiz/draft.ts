import type { components } from '@/lib/api-client/client'
import { fromVnInput, toVnInput } from '@/lib/vn-time'

export type AuthoringQuiz = components['schemas']['AuthoringQuiz']
export type QuizInput = components['schemas']['QuizDraft']
type Settings = AuthoringQuiz['settings']

/** Fields hold text while being typed. */
export type QuizForm = {
  settings: Omit<
    Settings,
    'opensAt' | 'closesAt' | 'timeLimitMinutes' | 'maxAttempts' | 'passScore'
  > & {
    opensAt: string
    closesAt: string
    timeLimitMinutes: string
    maxAttempts: string
    passScore: string
  }
  slots: Slot[]
}

export type Slot = Omit<AuthoringQuiz['slots'][number], 'points'> & {
  /** Of the row, for the browser only. */
  key: string
  points: string
}

export type QuizErrors = Partial<Record<keyof QuizForm['settings'] | 'slots', string>>

let lastKey = 0
export const newKey = () => `slot-${(lastKey += 1)}`

export function toForm({ settings, slots }: AuthoringQuiz): QuizForm {
  return {
    settings: {
      ...settings,
      opensAt: toVnInput(settings.opensAt),
      closesAt: toVnInput(settings.closesAt),
      timeLimitMinutes: settings.timeLimitMinutes?.toString() ?? '',
      maxAttempts: settings.maxAttempts?.toString() ?? '',
      passScore: String(settings.passScore),
    },
    slots: slots.map((slot) => ({ ...slot, key: newKey(), points: String(slot.points) })),
  }
}

/** "1,5" is how decimals are written here. NaN when it is no number. */
export const toNumber = (text: string) =>
  /^\d+([.,]\d{1,2})?$/.test(text.trim()) ? Number(text.trim().replace(',', '.')) : Number.NaN

export function totalPoints(slots: Slot[]): number {
  const cents = slots.reduce((sum, s) => sum + Math.round((toNumber(s.points) || 0) * 100), 0)
  return cents / 100
}

/** As the server takes it. Only for a form without errors. */
export function toInput({ settings, slots }: QuizForm): QuizInput {
  return {
    settings: {
      ...settings,
      opensAt: fromVnInput(settings.opensAt),
      closesAt: fromVnInput(settings.closesAt),
      timeLimitMinutes: settings.timeLimitMinutes ? Number(settings.timeLimitMinutes) : null,
      maxAttempts: settings.maxAttempts ? Number(settings.maxAttempts) : null,
      passScore: toNumber(settings.passScore),
    },
    slots: slots.map(({ questionId, topicId, points }) => ({
      questionId,
      topicId,
      points: toNumber(points),
    })),
  }
}

/** Compared as typed, so that an unfinished number still counts as a change. */
const asTyped = ({ settings, slots }: QuizForm) =>
  JSON.stringify([settings, slots.map((s) => [s.questionId, s.topicId, s.points])])

export const isSameQuiz = (a: QuizForm, b: QuizForm) => asTyped(a) === asTyped(b)

const wholeUpTo = (text: string, max: number) =>
  text === '' || (/^\d+$/.test(text) && Number(text) >= 1 && Number(text) <= max)

export function checkQuiz({ settings, slots }: QuizForm): QuizErrors {
  const errors: QuizErrors = {}
  const opens = fromVnInput(settings.opensAt)
  const closes = fromVnInput(settings.closesAt)
  if (opens && closes && closes <= opens) errors.closesAt = 'Giờ đóng phải sau giờ mở.'
  if (!wholeUpTo(settings.timeLimitMinutes, 1440)) {
    errors.timeLimitMinutes = 'Nhập số phút, từ 1 đến 1.440.'
  }
  if (!wholeUpTo(settings.maxAttempts, 100)) errors.maxAttempts = 'Nhập số lần, từ 1 đến 100.'
  const badPoints = slots.findIndex((s) => {
    const points = toNumber(s.points)
    return !(points > 0 && points <= 1000)
  })
  if (badPoints >= 0) {
    errors.slots = `Điểm của câu ${badPoints + 1} phải lớn hơn 0, tối đa 1.000, 2 chữ số thập phân.`
  }
  const pass = toNumber(settings.passScore)
  if (Number.isNaN(pass)) errors.passScore = 'Nhập số điểm, từ 0.'
  else if (pass > totalPoints(slots)) {
    errors.passScore = `Điểm đạt không quá tổng điểm (${formatPoints(totalPoints(slots))}).`
  }
  return errors
}

export const formatPoints = (points: number) => points.toLocaleString('vi-VN')
