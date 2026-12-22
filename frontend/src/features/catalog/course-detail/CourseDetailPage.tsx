import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'

import { Breadcrumb } from '@/components/app/Breadcrumb'
import { EmptyState } from '@/components/app/EmptyState'
import { Button } from '@/components/ui/button'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { ApiError } from '@/lib/problem'

import { courseDetailQuery, type CourseDetail } from '../api'
import { CourseAttachments } from './CourseAttachments'
import { CourseHero } from './CourseHero'
import { CourseInfo, CourseOverview } from './CourseInfo'
import { Curriculum } from './Curriculum'
import { membership } from './outline'

/** SCR-L03 Chi tiết khóa học (UC-03, UC-04). Figma 318:17999, 318:18106, 363:21588. */
export function CourseDetailPage({ slug }: { slug: string }) {
  const query = useQuery(courseDetailQuery(slug))
  const course = query.data

  if (!course) {
    if (!query.isError) return <CourseDetailSkeleton />
    return query.error instanceof ApiError && query.error.status === 404 ? (
      <EmptyState
        title="Không tìm thấy khóa học"
        description="Khóa học không tồn tại, đã ngừng hoặc không mở cho phòng ban của bạn."
        action={
          <Button asChild size="m">
            <Link to="/courses">Về Danh mục khóa học</Link>
          </Button>
        }
      />
    ) : (
      <EmptyState
        title="Không tải được khóa học"
        description="Kiểm tra kết nối mạng rồi thử lại."
        action={
          <Button size="m" onClick={() => void query.refetch()}>
            Thử lại
          </Button>
        }
      />
    )
  }

  return (
    <>
      <Breadcrumb
        parent={
          membership(course) ? (
            <Link to="/my-courses">Khóa học của tôi</Link>
          ) : (
            <Link to="/courses">Danh mục khóa học</Link>
          )
        }
        current={course.title}
      />
      <CourseDetailView course={course} />
    </>
  )
}

/** The page under its breadcrumb. `preview`: for who teaches the course, nothing to press but
 *  its lessons, with `onOpenLesson`. */
export function CourseDetailView({
  course,
  preview = false,
  onOpenLesson,
}: {
  course: CourseDetail
  preview?: boolean
  onOpenLesson?: (lessonId: string) => void
}) {
  const files = course.attachments
  return (
    <div className="flex flex-col gap-6">
      <CourseHero course={course} preview={preview} />
      <Tabs defaultValue="content" className="flex flex-col gap-6">
        <TabsList>
          <TabsTrigger value="content">Nội dung khóa học</TabsTrigger>
          <TabsTrigger value="overview">Tổng quan</TabsTrigger>
          {files.length ? (
            <TabsTrigger value="files">Tài liệu ({files.length})</TabsTrigger>
          ) : null}
        </TabsList>
        <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_340px]">
          <div>
            <TabsContent value="content">
              <Curriculum course={course} onOpenLesson={onOpenLesson} />
            </TabsContent>
            <TabsContent value="overview">
              <CourseOverview course={course} />
            </TabsContent>
            <TabsContent value="files">
              <CourseAttachments items={files} />
            </TabsContent>
          </div>
          <div className="flex flex-col gap-4">
            <CourseInfo course={course} />
            {files.length ? <CourseAttachments items={files} compact /> : null}
          </div>
        </div>
      </Tabs>
    </div>
  )
}

/** Nothing during the first 300 ms, like the lists (5.10). */
export function CourseDetailSkeleton() {
  return (
    <div
      role="status"
      aria-label="Đang tải khóa học"
      className="flex animate-in flex-col gap-6 delay-300 fill-mode-both fade-in-0"
    >
      <div className="h-5 w-64 animate-pulse rounded-md bg-subtle" />
      <div className="h-[440px] animate-pulse rounded-2xl border bg-subtle" />
      <div className="h-[360px] animate-pulse rounded-2xl border bg-subtle" />
    </div>
  )
}
