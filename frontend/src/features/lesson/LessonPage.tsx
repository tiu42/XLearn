import { useState } from 'react'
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
import { ApiError, errorMessage } from '@/lib/problem'

import { lessonQuery } from './api'
import { LessonNav } from './LessonNav'
import { TextLesson } from './TextLesson'

/** The frame of every lesson: header, content, outline (Figma 318:18348). */
export function LessonPage({
  slug,
  lessonId,
  userId,
}: {
  slug: string
  lessonId: string
  userId: string
}) {
  const query = useQuery(courseDetailQuery(slug))
  const course = query.data

  if (!course) {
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

  return (
    <div className="flex min-h-svh flex-col bg-surface">
      <LessonHeader course={course} lessonId={lessonId} />
      <div className="flex flex-1">
        <main className="min-w-0 flex-1 px-5 pt-7 pb-10 lg:px-10">
          <div className="mx-auto max-w-[960px]">
            <LessonContent key={lessonId} course={course} lessonId={lessonId} userId={userId} />
          </div>
        </main>
        <aside
          aria-label="Nội dung khóa học"
          className="sticky top-[69px] hidden h-[calc(100svh-69px)] w-80 shrink-0 overflow-y-auto border-l bg-panel p-5 lg:block"
        >
          <h2 className="mb-3 px-4 text-sm leading-[21px] font-semibold">Nội dung khóa học</h2>
          <OutlineList course={course} currentId={lessonId} compact />
        </aside>
      </div>
    </div>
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

function LessonContent({
  course,
  lessonId,
  userId,
}: {
  course: CourseDetail
  lessonId: string
  userId: string
}) {
  const query = useQuery(lessonQuery(lessonId))
  const lesson = query.data

  if (!lesson) {
    if (!query.isError) return <ContentSkeleton />
    return (
      <LessonError
        course={course}
        lessonId={lessonId}
        error={query.error}
        onRetry={() => void query.refetch()}
      />
    )
  }
  // A lesson of another course does not exist under this course's address.
  if (lesson.courseId !== course.id) return <LessonNotFound slug={course.slug} />
  if (lesson.body) {
    return <TextLesson course={course} lesson={lesson} body={lesson.body} userId={userId} />
  }
  return (
    <div className="flex flex-col gap-6">
      {lesson.type === 'TEXT' ? (
        <EmptyState
          title="Bài này chưa có nội dung"
          description="Giảng viên chưa xuất bản nội dung. Bạn quay lại sau nhé."
        />
      ) : (
        <EmptyState
          title="Loại bài học này đang được xây dựng"
          description="Hiện bạn học được các bài đọc. Video, slide và quiz sẽ có sau."
        />
      )}
      <LessonNav
        course={course}
        lessonId={lessonId}
        completed={lesson.progressStatus === 'COMPLETED'}
      />
    </div>
  )
}

function LessonError({
  course,
  lessonId,
  error,
  onRetry,
}: {
  course: CourseDetail
  lessonId: string
  error: Error
  onRetry: () => void
}) {
  // Any other 4xx (a malformed id) is a lesson that does not exist.
  if (!(error instanceof ApiError) || error.status >= 500 || error.status === 401) {
    return <LoadFailed onRetry={onRetry} />
  }
  if (error.status !== 403) return <LessonNotFound slug={course.slug} />

  const lessons = course.modules.flatMap((m) => m.lessons)
  const neededId = lessons.find((l) => l.id === lessonId)?.prerequisiteLessonId
  const needed =
    error.code === 'PREREQUISITE_REQUIRED' ? lessons.find((l) => l.id === neededId) : undefined
  if (needed) {
    return (
      <EmptyState
        title="Bài này chưa mở"
        description={`Bạn cần học xong “${needed.title}” trước.`}
        action={
          <Button asChild size="m">
            <Link
              to="/learn/$slug/lessons/$lessonId"
              params={{ slug: course.slug, lessonId: needed.id }}
            >
              Học bài đó
            </Link>
          </Button>
        }
      />
    )
  }
  return (
    <EmptyState
      title="Bạn chưa mở được bài này"
      description={errorMessage(error)}
      action={<CourseLink slug={course.slug} />}
    />
  )
}

function LoadFailed({ onRetry }: { onRetry: () => void }) {
  return (
    <EmptyState
      title="Không tải được bài học"
      description="Kiểm tra kết nối mạng rồi thử lại."
      action={
        <Button size="m" onClick={onRetry}>
          Thử lại
        </Button>
      }
    />
  )
}

function LessonNotFound({ slug }: { slug: string }) {
  return (
    <EmptyState
      title="Không tìm thấy bài học"
      description="Bài học không tồn tại hoặc đã được gỡ khỏi khóa."
      action={<CourseLink slug={slug} />}
    />
  )
}

function CourseLink({ slug }: { slug: string }) {
  return (
    <Button asChild size="m">
      <Link to="/courses/$slug" params={{ slug }}>
        Về trang khóa học
      </Link>
    </Button>
  )
}

/** Nothing during the first 300 ms, like the lists (5.10). */
function ContentSkeleton() {
  return (
    <div
      role="status"
      aria-label="Đang tải bài học"
      className="flex animate-in flex-col gap-4 delay-300 fill-mode-both fade-in-0"
    >
      <div className="h-9 w-2/3 animate-pulse rounded-md bg-subtle" />
      <div className="h-4 w-48 animate-pulse rounded-md bg-subtle" />
      <div className="h-64 animate-pulse rounded-xl bg-subtle" />
    </div>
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
