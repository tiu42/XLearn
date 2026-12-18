import { formatInstructors } from '@/components/app/course/format'
import type { CourseDetail } from '@/features/catalog/api'

/** Under the slides or the video: the lesson's title and who teaches it (Figma 318:18213). */
export function LessonHeading({ course, title }: { course: CourseDetail; title: string }) {
  const instructors = formatInstructors(course.instructors.map((i) => i.fullName))
  return (
    <div className="flex flex-col gap-1 wrap-anywhere">
      <h1 className="text-2xl leading-9 font-bold tracking-[-0.48px]">{title}</h1>
      {instructors ? (
        <p className="text-sm leading-[21px] text-muted-foreground">Giảng viên: {instructors}</p>
      ) : null}
    </div>
  )
}
