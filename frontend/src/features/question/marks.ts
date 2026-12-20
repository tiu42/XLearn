/** How a graded answer row is marked, and its look (reviews, in-video results). */
export type Mark = 'right' | 'wrong' | 'chosen' | 'plain'

/** The look of an answer row by how it was marked. */
export const ROW: Record<Mark, string> = {
  right: 'border-[1.5px] border-success bg-success-subtle',
  wrong: 'border-[1.5px] border-primary bg-brand-subtle',
  chosen: 'border-[1.5px] border-primary bg-brand-subtle',
  plain: 'border bg-surface',
}
