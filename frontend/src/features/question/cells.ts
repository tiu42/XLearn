import type { ReviewItem } from './ReviewCard'

/** The states of a numbered question cell, in quizzes and exams. */
export type CellState = 'empty' | 'answered' | 'current' | 'flagged' | 'right' | 'wrong' | 'done'

// Figma "Question Cell" (212:12734), plus right / wrong for the review (328:14896).
export const CELL: Record<CellState, string> = {
  empty: 'border-input bg-surface text-text-secondary',
  answered: 'border-foreground bg-foreground text-primary-foreground',
  current: 'border-2 border-primary bg-surface text-primary-700',
  flagged: 'border-warning bg-warning-subtle text-warning',
  right: 'border-success bg-success text-primary-foreground',
  wrong: 'border-primary bg-primary text-primary-foreground',
  done: 'border-input bg-subtle text-foreground',
}

/** The cell of a reviewed question in the navigation grid. */
export function reviewCellState(q: Pick<ReviewItem, 'isCorrect'>): CellState {
  if (q.isCorrect === true) return 'right'
  if (q.isCorrect === false) return 'wrong'
  return 'done'
}
