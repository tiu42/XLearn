import { Clock, UserRound } from 'lucide-react'

import { BookIcon } from '@/components/app/BookIcon'
import { MetaList, type CourseItem, type CourseMeta } from '@/components/app/course/CourseItems'
import {
  actionLabel,
  formatDuration,
  formatInstructors,
  LEVEL_LABEL,
} from '@/components/app/course/format'

import type { CourseCard } from './api'

/** A course of the catalog as a card or a row; also on the learner's home page. */
export function toCatalogItem(course: CourseCard): CourseItem {
  const meta: CourseMeta[] = [
    ...(course.estimatedMinutes
      ? [{ icon: <Clock />, text: formatDuration(course.estimatedMinutes) }]
      : []),
    { icon: <BookIcon />, text: `${course.lessonCount} bài học` },
  ]
  const instructors = formatInstructors(course.instructorNames)
  const pct = course.progressPct ?? 0
  const completed = pct >= 100
  return {
    id: course.id,
    slug: course.slug,
    title: course.title,
    coverUrl: course.coverUrl,
    tags: [
      { label: LEVEL_LABEL[course.level] },
      // "Chỉ định" also means joined, so one label is enough.
      ...(course.enrollmentType === 'ASSIGNED'
        ? [{ label: 'Chỉ định', tone: 'brand' as const }]
        : course.enrolled
          ? [{ label: 'Đã tham gia' }]
          : []),
    ],
    dueState: course.dueState,
    summary: course.enrolled ? null : course.shortDescription,
    gridMeta: <MetaList items={meta} />,
    listMeta: instructors ? [...meta, { icon: <UserRound />, text: instructors }] : meta,
    progress: course.enrolled ? { pct, completed } : null,
    action: course.enrolled ? actionLabel(pct, completed) : undefined,
  }
}
