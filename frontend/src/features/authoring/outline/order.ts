import type { Outline } from './api'

/** The whole tree, as the server takes it. */
export type Order = { id: string; lessonIds: string[] }[]

export const orderOf = (outline: Outline): Order =>
  outline.modules.map((m) => ({ id: m.id, lessonIds: m.lessons.map((l) => l.id) }))

export const sameOrder = (a: Order, b: Order) => JSON.stringify(a) === JSON.stringify(b)

/** The outline with its chapters and lessons in this order. */
export function arrange(outline: Outline, order: Order): Outline {
  const modules = new Map(outline.modules.map((m) => [m.id, m]))
  const lessons = new Map(outline.modules.flatMap((m) => m.lessons).map((l) => [l.id, l]))
  return {
    ...outline,
    modules: order.flatMap(({ id, lessonIds }) => {
      const module = modules.get(id)
      if (!module) return []
      return { ...module, lessons: lessonIds.flatMap((l) => lessons.get(l) ?? []) }
    }),
  }
}

export function moveModule(order: Order, id: string, to: number): Order {
  const next = order.filter((m) => m.id !== id)
  const module = order.find((m) => m.id === id)
  if (module) next.splice(to, 0, module)
  return next
}

/** Puts a lesson at `index` of a chapter, its own or another. */
export function placeLesson(order: Order, id: string, moduleId: string, index: number): Order {
  return order.map((module) => {
    const lessonIds = module.lessonIds.filter((l) => l !== id)
    if (module.id === moduleId) lessonIds.splice(index, 0, id)
    return { ...module, lessonIds }
  })
}

/** One step up or down, into the next chapter at the edge; null when there is nowhere to go. */
export function stepLesson(order: Order, id: string, step: -1 | 1): Order | null {
  const at = order.findIndex((m) => m.lessonIds.includes(id))
  if (at < 0) return null
  const index = order[at].lessonIds.indexOf(id) + step
  if (index >= 0 && index < order[at].lessonIds.length) {
    return placeLesson(order, id, order[at].id, index)
  }
  const other = order.at(at + step < 0 ? order.length : at + step)
  return other ? placeLesson(order, id, other.id, step < 0 ? other.lessonIds.length : 0) : null
}
