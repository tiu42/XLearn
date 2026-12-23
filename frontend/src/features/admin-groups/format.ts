import type { Department } from '@/features/authoring/api'
import type { JobTitle } from '@/features/admin-users/api'

import type { GroupCriteria, UserGroupRow } from './api'

/** "Phòng ban = Khối Kinh doanh, gồm phòng ban con VÀ chức danh = …" (Figma 354:20684). */
export function criteriaLabel(
  criteria: GroupCriteria | null,
  departments: Department[],
  jobTitles: JobTitle[],
): string {
  if (!criteria) return 'Thêm thủ công'
  const name = (list: { id: string; name: string }[], id: string) =>
    list.find((x) => x.id === id)?.name ?? '?'
  const parts: string[] = []
  if (criteria.departmentIds?.length) {
    parts.push(
      `Phòng ban = ${criteria.departmentIds.map((id) => name(departments, id)).join(', ')}${
        criteria.includeSubDepartments === false ? '' : ', gồm phòng ban con'
      }`,
    )
  }
  if (criteria.jobTitleIds?.length) {
    parts.push(`Chức danh = ${criteria.jobTitleIds.map((id) => name(jobTitles, id)).join(', ')}`)
  }
  return parts.join(' VÀ ')
}

export function usageLabel(usage: UserGroupRow['usage']): string {
  const parts = [
    usage.courses ? `${usage.courses} khóa` : null,
    usage.exams ? `${usage.exams} kỳ thi` : null,
  ].filter(Boolean)
  return parts.length ? parts.join(' · ') : '—'
}
