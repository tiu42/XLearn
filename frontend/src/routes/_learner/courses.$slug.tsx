import { createFileRoute } from '@tanstack/react-router'

import { courseDetailQuery } from '@/features/catalog/api'
import { CourseDetailPage } from '@/features/catalog/course-detail/CourseDetailPage'

// SCR-L03 Chi tiết khóa học (UC-03), nút Tham gia (UC-04).
export const Route = createFileRoute('/_learner/courses/$slug')({
  // Starts the request (also on hover) without holding the navigation.
  loader: ({ context, params }) => {
    void context.queryClient.prefetchQuery(courseDetailQuery(params.slug))
  },
  component: CourseRoute,
})

function CourseRoute() {
  const { slug } = Route.useParams()
  return <CourseDetailPage key={slug} slug={slug} />
}
