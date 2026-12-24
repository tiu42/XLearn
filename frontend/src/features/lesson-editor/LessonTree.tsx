import { Link } from '@tanstack/react-router'

import { ScrollArea } from '@/components/app/ScrollArea'
import type { Outline } from '@/features/authoring/outline/api'
import { LESSON_TYPES, lessonNumbers } from '@/features/authoring/outline/format'

/** Beside the lesson: the rest of the course, to go from one lesson to another. */
export function LessonTree({ outline }: { outline: Outline }) {
  const numbers = lessonNumbers(outline)
  return (
    <nav
      aria-label="Cấu trúc khóa học"
      className="sticky top-6 flex max-h-[calc(100svh-3rem)] flex-col gap-3 rounded-2xl border bg-card py-5 max-xl:hidden"
    >
      <div className="flex items-baseline justify-between gap-2 px-5">
        <h2 className="text-base leading-6 font-semibold">Cấu trúc khóa học</h2>
        <Link
          to="/teach/courses/$courseId/content"
          params={{ courseId: outline.courseId }}
          className="shrink-0 rounded-sm text-[13px] font-medium text-primary-700 outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          Sắp xếp
        </Link>
      </div>
      <ScrollArea className="min-h-0 flex-1" contentClassName="flex flex-col gap-3 px-3">
        {outline.modules.map((module, i) => (
          <section key={module.id}>
            <h3 className="px-2 py-1 text-xs leading-4 font-semibold break-words text-text-secondary uppercase">
              Chương {i + 1} · {module.title}
            </h3>
            <ul>
              {module.lessons.map((lesson) => {
                const { Icon, label } = LESSON_TYPES[lesson.type]
                return (
                  <li key={lesson.id}>
                    <Link
                      to="/teach/lessons/$lessonId/edit"
                      params={{ lessonId: lesson.id }}
                      className="flex items-center gap-2.5 rounded-[10px] px-3 py-2 text-[13px] leading-5 text-text-secondary outline-none hover:bg-subtle focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset aria-[current=page]:bg-brand-subtle aria-[current=page]:font-semibold aria-[current=page]:text-primary-700"
                    >
                      <Icon aria-label={label} className="size-4 shrink-0" />
                      <span className="min-w-0 break-words">
                        {numbers.get(lesson.id)} {lesson.title}
                      </span>
                    </Link>
                  </li>
                )
              })}
            </ul>
          </section>
        ))}
      </ScrollArea>
    </nav>
  )
}
