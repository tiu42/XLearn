import type { components } from '@/lib/api-client/client'

import type { AuthoringExam, ExamQuestionsInput } from './api'
import { toNumber } from './form'

type Fixed = AuthoringExam['fixed'][number]
type Difficulty = Fixed['difficulty']
type Source = components['schemas']['ExamQuestionSource']

/** Numbers hold text while being typed. */
export type FixedDraft = Omit<Fixed, 'points'> & { points: string }
export type RuleDraft = {
  /** Of the row, for the browser only. */
  key: string
  topicId: string
  topicName: string
  /** Empty for any. */
  difficulty: Difficulty | ''
  count: string
  points: string
}
export type Paper = { fixed: FixedDraft[]; rules: RuleDraft[] }

const MAX_QUESTIONS = 200
const MAX_RULES = 50

let lastKey = 0
const newKey = () => `rule-${(lastKey += 1)}`

export const newRule = (): RuleDraft => ({
  key: newKey(),
  topicId: '',
  topicName: '',
  difficulty: '',
  count: '5',
  points: '1',
})

const written = (points: number) => String(points).replace('.', ',')

export function toPaper({ fixed, rules }: AuthoringExam): Paper {
  return {
    fixed: fixed.map((row) => ({ ...row, points: written(row.points) })),
    rules: rules.map((rule) => ({
      key: newKey(),
      topicId: rule.topicId,
      topicName: rule.topicName,
      difficulty: rule.difficulty ?? '',
      count: String(rule.questionCount),
      points: written(rule.pointsEach),
    })),
  }
}

/** Compared as typed, so that an unfinished number still counts as a change. */
const asTyped = ({ fixed, rules }: Paper) =>
  JSON.stringify([
    fixed.map((row) => [row.questionId, row.points]),
    rules.map((rule) => [rule.topicId, rule.difficulty, rule.count, rule.points]),
  ])

export const isSamePaper = (a: Paper, b: Paper) => asTyped(a) === asTyped(b)

const countOf = (rule: RuleDraft) => (/^\d+$/.test(rule.count) ? Number(rule.count) : 0)

export function totalsOf({ fixed, rules }: Paper): { questions: number; points: number } {
  const cents = (points: string) => Math.round((toNumber(points) || 0) * 100)
  return {
    questions: fixed.length + rules.reduce((sum, rule) => sum + countOf(rule), 0),
    points:
      (fixed.reduce((sum, row) => sum + cents(row.points), 0) +
        rules.reduce((sum, rule) => sum + cents(rule.points) * countOf(rule), 0)) /
      100,
  }
}

/** What the bank has for a rule, fixed questions and other rules left aside; null if unknown. */
export function availableFor(rule: RuleDraft, sources: Source[]): number | null {
  const topic = sources.flatMap((course) => course.topics).find((t) => t.id === rule.topicId)
  if (!topic) return null
  const { easy, medium, hard } = topic
  return { EASY: easy, MEDIUM: medium, HARD: hard, '': easy + medium + hard }[rule.difficulty]
}

/** What keeps it from being saved. A draft may still be short of questions. */
export function checkPaper(paper: Paper): string[] {
  const { fixed, rules } = paper
  const badPoints = (points: string) => !(toNumber(points) >= 0 && toNumber(points) <= 1000)
  const pairs = rules.map((rule) => `${rule.topicId} ${rule.difficulty}`)
  return [
    fixed.some((row) => badPoints(row.points)) || rules.some((rule) => badPoints(rule.points))
      ? 'Điểm là số từ 0 đến 1.000, tối đa 2 chữ số thập phân.'
      : null,
    rules.some((rule) => !rule.topicId) ? 'Chọn topic cho mọi quy tắc bốc câu.' : null,
    rules.some((rule) => countOf(rule) < 1) ? 'Mỗi quy tắc bốc ít nhất 1 câu.' : null,
    new Set(pairs).size < pairs.length
      ? 'Mỗi cặp topic và độ khó chỉ có một quy tắc. Gộp các quy tắc trùng.'
      : null,
    totalsOf(paper).questions > MAX_QUESTIONS ? `Đề tối đa ${MAX_QUESTIONS} câu.` : null,
    rules.length > MAX_RULES ? `Tối đa ${MAX_RULES} quy tắc.` : null,
  ].filter((problem) => problem !== null)
}

/** As the server takes it. Only for a paper without problems. */
export function toQuestionsInput({ fixed, rules }: Paper): ExamQuestionsInput {
  return {
    fixed: fixed.map((row) => ({ questionId: row.questionId, points: toNumber(row.points) })),
    rules: rules.map((rule) => ({
      topicId: rule.topicId,
      difficulty: rule.difficulty || null,
      questionCount: countOf(rule),
      pointsEach: toNumber(rule.points),
    })),
  }
}
