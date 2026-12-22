import { Link } from '@tanstack/react-router'

const TAB =
  'flex h-9 items-center gap-2 rounded-[9px] px-3.5 text-sm font-medium text-text-secondary outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 aria-[current=page]:bg-surface aria-[current=page]:font-semibold aria-[current=page]:text-foreground aria-[current=page]:shadow-sm'

/** The pages of a course (Figma 339:15859), and its report (UC-21). */
export function CourseTabs({
  courseId,
  learnerCount,
}: {
  courseId: string
  learnerCount: number | undefined
}) {
  return (
    <nav
      aria-label="Các trang của khóa học"
      className="mb-5 flex w-fit flex-wrap gap-1 rounded-xl bg-subtle p-1"
    >
      <Link to="/teach/courses/$courseId/edit" params={{ courseId }} className={TAB}>
        Thông tin
      </Link>
      <Link to="/teach/courses/$courseId/content" params={{ courseId }} className={TAB}>
        Nội dung
      </Link>
      <Link to="/teach/courses/$courseId/questions" params={{ courseId }} className={TAB}>
        Ngân hàng câu hỏi
      </Link>
      <Link to="/teach/courses/$courseId/learners" params={{ courseId }} className={TAB}>
        Người học
        <span className="text-xs font-medium text-muted-foreground">{learnerCount}</span>
      </Link>
      <Link to="/teach/courses/$courseId/report" params={{ courseId }} className={TAB}>
        Báo cáo
      </Link>
    </nav>
  )
}
