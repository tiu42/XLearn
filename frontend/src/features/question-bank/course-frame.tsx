import { Link } from '@tanstack/react-router'

import type { AuthoringCourse } from '@/features/authoring/api'
import { CourseHeader } from '@/features/authoring/CourseHeader'
import { CourseTabs } from '@/features/authoring/CourseTabs'

import { ListLink, type BankFrame } from './place'

/** The bank of a course, in the course's pages. */
export function courseFrame(course: AuthoringCourse): BankFrame {
  const place = { kind: 'course', courseId: course.id } as const
  return {
    place,
    bank: { kind: 'course', id: course.id },
    header: (actions) => (
      <>
        <CourseHeader course={course}>{actions}</CourseHeader>
        <CourseTabs courseId={course.id} learnerCount={course.learnerCount} />
      </>
    ),
    crumbs: [
      <Link to="/teach/courses">Khóa học của tôi</Link>,
      <ListLink place={place}>{course.title}</ListLink>,
    ],
  }
}
