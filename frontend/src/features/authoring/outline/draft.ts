import { uuid7 } from '@/lib/uuid'

import type { LessonType, Outline, OutlineInput, OutlineLesson } from './api'

// The outline while it is being changed: nothing here reaches the server before it is saved.

export function addModule(outline: Outline, title: string): Outline {
  const module = { id: uuid7(), title, isDefault: false, lessons: [] }
  return { ...outline, modules: [...outline.modules, module] }
}

export function renameModule(outline: Outline, id: string, title: string): Outline {
  return { ...outline, modules: outline.modules.map((m) => (m.id === id ? { ...m, title } : m)) }
}

export function addLesson(
  outline: Outline,
  moduleId: string,
  type: LessonType,
  title: string,
): Outline {
  const lesson: OutlineLesson = {
    id: uuid7(),
    title,
    type,
    status: 'DRAFT',
    isRequired: true,
    estimatedMinutes: null,
    prerequisiteLessonId: null,
    contentState: type === 'QUIZ' ? 'NO_QUESTIONS' : 'EMPTY',
    hasUnpublishedChanges: false,
    questionCount: null,
    slideCount: null,
    timeLimitMinutes: null,
    maxAttempts: null,
    hasLearners: false,
  }
  return {
    ...outline,
    modules: outline.modules.map((m) =>
      m.id === moduleId ? { ...m, lessons: [...m.lessons, lesson] } : m,
    ),
  }
}

export function removeModule(base: Outline, outline: Outline, id: string): Outline {
  const lessons = outline.modules.find((m) => m.id === id)?.lessons ?? []
  const modules = outline.modules.filter((m) => m.id !== id)
  return withoutLessons(base, { ...outline, modules }, new Set(lessons.map((l) => l.id)))
}

export const removeLesson = (base: Outline, outline: Outline, id: string): Outline =>
  withoutLessons(base, outline, new Set([id]))

/** The others need them no more; one just restored goes back to the archived ones. */
function withoutLessons(base: Outline, outline: Outline, ids: Set<string>): Outline {
  const archived = new Set(outline.archivedLessons.map((l) => l.id))
  return {
    ...outline,
    modules: outline.modules.map((m) => ({
      ...m,
      lessons: m.lessons
        .filter((l) => !ids.has(l.id))
        .map((l) =>
          l.prerequisiteLessonId && ids.has(l.prerequisiteLessonId)
            ? { ...l, prerequisiteLessonId: null }
            : l,
        ),
    })),
    archivedLessons: base.archivedLessons.filter((l) => archived.has(l.id) || ids.has(l.id)),
  }
}

/** At the end of its chapter, which comes back too when it is gone. */
export function restoreLesson(outline: Outline, id: string): Outline {
  const lesson = outline.archivedLessons.find((l) => l.id === id)
  if (!lesson) return outline
  const { moduleId, moduleTitle } = lesson
  const modules = outline.modules.some((m) => m.id === moduleId)
    ? outline.modules
    : [...outline.modules, { id: moduleId, title: moduleTitle, isDefault: false, lessons: [] }]
  return {
    ...outline,
    modules: modules.map((m) => (m.id === moduleId ? { ...m, lessons: [...m.lessons, lesson] } : m)),
    archivedLessons: outline.archivedLessons.filter((l) => l.id !== id),
  }
}

/** What the server takes: only a lesson it does not know comes with a name and a type. */
export function toInput(base: Outline, outline: Outline): OutlineInput {
  const known = new Set([...lessonsOf(base), ...base.archivedLessons].map((l) => l.id))
  return {
    modules: outline.modules.map(({ id, title, lessons }) => ({
      id,
      title,
      lessons: lessons.map((l) =>
        known.has(l.id) ? { id: l.id } : { id: l.id, title: l.title, type: l.type },
      ),
    })),
  }
}

export const isChanged = (base: Outline, outline: Outline) =>
  JSON.stringify(toInput(base, outline)) !== JSON.stringify(toInput(base, base))

/** Chapters and lessons that are only here: new, or restored but not saved. */
export function unsavedIds(base: Outline, outline: Outline): Set<string> {
  const saved = new Set([...base.modules, ...lessonsOf(base)].map((x) => x.id))
  return new Set(
    [...outline.modules, ...lessonsOf(outline)].map((x) => x.id).filter((id) => !saved.has(id)),
  )
}

/** What saving takes away, in words; empty when nothing (UC-16 6a). */
export function removalEffects(base: Outline, outline: Outline): string[] {
  const kept = new Set([...outline.modules, ...lessonsOf(outline)].map((x) => x.id))
  const modules = base.modules.filter((m) => !kept.has(m.id)).length
  const lessons = lessonsOf(base).filter((l) => !kept.has(l.id))
  const removed = new Set(lessons.map((l) => l.id))
  // What learners have stays until the next publishing (24/12/2026).
  const waiting = lessons.filter((l) => l.status === 'PUBLISHED').length
  const archived = lessons.filter((l) => l.status !== 'PUBLISHED' && l.hasLearners).length
  const deleted = lessons.length - waiting - archived
  const freed = lessonsOf(base).filter(
    (l) => kept.has(l.id) && l.prerequisiteLessonId && removed.has(l.prerequisiteLessonId),
  )
  return [
    modules > 0 && `Xóa ${modules} chương.`,
    waiting > 0 &&
      `Bỏ ${waiting} bài người học đang thấy: có hiệu lực khi khóa được xuất bản lại, trước đó khôi phục được ở cuối trang.`,
    deleted > 0 && `Xóa ${deleted} bài, không khôi phục được.`,
    archived > 0 && `Lưu trữ ${archived} bài đã có người học, khôi phục được ở cuối trang.`,
    freed.length > 0 &&
      `${freed.map((l) => `“${l.title}”`).join(', ')} sẽ không còn bài điều kiện.`,
  ].filter((effect) => effect !== false)
}

/** A lesson that `next` puts before the one it needs, though it was after it until now. */
export function brokenPrerequisite(outline: Outline, next: Outline) {
  const before = new Set(outOfOrder(outline).map((l) => l.id))
  const lesson = outOfOrder(next).find((l) => !before.has(l.id))
  const needed = lessonsOf(next).find((l) => l.id === lesson?.prerequisiteLessonId)
  return lesson && needed ? { lesson, needed } : null
}

function outOfOrder(outline: Outline): OutlineLesson[] {
  const lessons = lessonsOf(outline)
  const at = new Map(lessons.map((l, i) => [l.id, i]))
  return lessons.filter((l, i) => (at.get(l.prerequisiteLessonId ?? '') ?? -1) > i)
}

function lessonsOf(outline: Outline): OutlineLesson[] {
  return outline.modules.flatMap((m) => m.lessons)
}
