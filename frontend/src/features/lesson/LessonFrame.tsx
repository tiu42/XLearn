import { useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { ArrowLeft, List } from 'lucide-react'

import { ProgressBar } from '@/components/app/course/ProgressBar'
import { EmptyState } from '@/components/app/EmptyState'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import { courseDetailQuery, type CourseDetail } from '@/features/catalog/api'
import { lessonLabels, membership } from '@/features/catalog/course-detail/outline'
import { OutlineList } from '@/features/catalog/course-detail/OutlineList'
import { ApiError } from '@/lib/problem'

import { ContentSkeleton, LoadFailed } from './LessonStates'

/** Loads the course a lesson page belongs to; its outline frames every lesson page. */
export function CourseLoader({
  slug,
  children,
}: {
  slug: string
  children: (course: CourseDetail) => ReactNode
}) {
  const query = useQuery(courseDetailQuery(slug))
  const course = query.data

  if (course) return children(course)
  if (!query.isError) return <Skeleton />
  const missing = query.error instanceof ApiError && query.error.status === 404
  return (
    <div className="mx-auto max-w-[960px] px-5 py-10">
      {missing ? (
        <EmptyState
          title="Không tìm thấy khóa học"
          description="Khóa học không tồn tại, đã ngừng hoặc không mở cho phòng ban của bạn."
          action={
            <Button asChild size="m">
              <Link to="/my-courses">Về Khóa học của tôi</Link>
            </Button>
          }
        />
      ) : (
        <LoadFailed onRetry={() => void query.refetch()} />
      )}
    </div>
  )
}

/**
 * The frame of every lesson page: header, content, side panel (Figma 318:18348). The side
 * panel is the course outline unless the page brings its own, as a quiz attempt does.
 */
export function LessonFrame({
  course,
  lessonId,
  aside,
  children,
}: {
  course: CourseDetail
  lessonId: string
  aside?: ReactNode
  children: ReactNode
}) {
  return (
    <div className="flex min-h-svh flex-col bg-surface">
      <LessonHeader course={course} lessonId={lessonId} />
      <div className="flex flex-1">
        <main className="min-w-0 flex-1 px-5 pt-7 pb-10 lg:px-10">
          <div className="mx-auto max-w-[960px]">{children}</div>
        </main>
        <aside
          aria-label={aside ? 'Bảng bên' : 'Nội dung khóa học'}
          className="sticky top-[69px] hidden h-[calc(100svh-69px)] w-80 shrink-0 overflow-y-auto border-l bg-panel p-5 lg:block"
        >
          {aside ?? <CourseOutline course={course} lessonId={lessonId} />}
        </aside>
      </div>
    </div>
  )
}

export function CourseOutline({ course, lessonId }: { course: CourseDetail; lessonId: string }) {
  return (
    <>
      <h2 className="mb-3 px-4 text-sm leading-[21px] font-semibold">Nội dung khóa học</h2>
      <OutlineList course={course} currentId={lessonId} compact />
    </>
  )
}

function LessonHeader({ course, lessonId }: { course: CourseDetail; lessonId: string }) {
  const [outlineOpen, setOutlineOpen] = useState(false)
  const member = membership(course)
  const lesson = course.modules.flatMap((m) => m.lessons).find((l) => l.id === lessonId)
  return (
    <header className="sticky top-0 z-10 flex h-[69px] items-center gap-3 border-b bg-surface px-5 lg:gap-6 lg:px-8">
      <Link
        to="/courses/$slug"
        params={{ slug: course.slug }}
        className="flex min-h-11 shrink-0 items-center gap-2 rounded-lg text-sm leading-[21px] font-medium text-text-secondary outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        <ArrowLeft aria-hidden className="size-[18px]" />
        <span className="max-sm:sr-only">Quay lại</span>
      </Link>
      <span aria-hidden className="h-6 w-px bg-border" />
      <div className="min-w-0 flex-1">
        <p className="truncate text-xs leading-[18px] text-muted-foreground">{course.title}</p>
        {lesson ? (
          <p className="truncate text-sm leading-[21px] font-semibold">
            {lessonLabels(course).get(lesson.id)} · {lesson.title}
          </p>
        ) : null}
      </div>
      {member ? (
        <ProgressBar
          label="Tiến độ khóa học"
          pct={member.progressPct}
          text={`${member.completedLessonCount}/${course.lessonCount} bài`}
          tone={member.status === 'COMPLETED' ? 'success' : 'brand'}
          className="w-[260px] gap-3 max-md:hidden"
        />
      ) : null}
      <Sheet open={outlineOpen} onOpenChange={setOutlineOpen}>
        <SheetTrigger asChild>
          <Button variant="outline" size="s" className="bg-surface lg:hidden">
            <List />
            Mục lục
          </Button>
        </SheetTrigger>
        <SheetContent aria-describedby={undefined} className="bg-panel p-5">
          <SheetTitle className="mb-3 px-4 text-sm leading-[21px]">Nội dung khóa học</SheetTitle>
          <OutlineList
            course={course}
            currentId={lessonId}
            compact
            onNavigate={() => setOutlineOpen(false)}
          />
        </SheetContent>
      </Sheet>
    </header>
  )
}

function Skeleton() {
  return (
    <div className="min-h-svh bg-surface">
      <div className="h-[69px] border-b" />
      <div className="mx-auto max-w-[960px] px-5 pt-7">
        <ContentSkeleton />
      </div>
    </div>
  )
}
