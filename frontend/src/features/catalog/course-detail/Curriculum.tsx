import type { CourseDetail } from '../api'
import { hasStarted, isFlat, lessonCountText, membership } from './outline'
import { OutlineList } from './OutlineList'

/** Figma 318:18049. */
export function Curriculum({
  course,
  onOpenLesson,
}: {
  course: CourseDetail
  /** In the preview: every lesson opens, through this instead of its page. */
  onOpenLesson?: (lessonId: string) => void
}) {
  const { modules } = course
  const resumeId = membership(course)?.resumeLessonId ?? null

  return (
    <section className="overflow-hidden rounded-2xl border bg-card">
      <header className="flex flex-wrap items-center justify-between gap-x-4 px-5 pt-5 pb-3">
        <h2 className="text-lg leading-[26px] font-semibold tracking-[-0.18px]">Mục lục</h2>
        <p className="text-[13px] leading-5 text-muted-foreground">
          {isFlat(course) || modules.length === 0 ? null : `${modules.length} chương · `}
          {lessonCountText(course, 'bài')}
        </p>
      </header>
      {modules.length === 0 ? (
        <p className="border-t px-5 py-8 text-center text-sm text-muted-foreground">
          Khóa học chưa có bài học nào.
        </p>
      ) : null}
      <OutlineList
        course={course}
        currentId={hasStarted(course) ? resumeId : null}
        initiallyOpenId={resumeId}
        onOpenLesson={onOpenLesson}
      />
    </section>
  )
}
