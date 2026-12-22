import type { ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'

import { EmptyState } from '@/components/app/EmptyState'
import { Button } from '@/components/ui/button'
import type { AuthoringCourse } from '@/features/authoring/api'
import { courseSummaryQuery } from '@/features/learners/api'
import { ContentSkeleton } from '@/features/lesson/LessonStates'
import { ApiError } from '@/lib/problem'

/** The course around the pages of its bank, or why it is not there. */
export function WithCourse({
  courseId,
  children,
}: {
  courseId: string
  children: (course: AuthoringCourse) => ReactNode
}) {
  const query = useQuery(courseSummaryQuery(courseId))
  if (query.data) return children(query.data)
  if (!query.isError) return <ContentSkeleton />
  const missing = query.error instanceof ApiError && [400, 404].includes(query.error.status)
  return missing ? (
    <EmptyState
      title="Không tìm thấy khóa học"
      description="Khóa học không tồn tại, đã bị xóa hoặc bạn không phụ trách khóa này."
      action={
        <Button asChild size="m">
          <Link to="/teach/courses">Khóa học của tôi</Link>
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

