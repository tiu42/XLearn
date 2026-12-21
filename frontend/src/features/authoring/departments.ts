import type { Department } from './api'

export type DepartmentNode = { department: Department; depth: number; ancestors: string[] }

/** Without case and accents, to compare what is typed. */
export const plain = (text: string) =>
  text.normalize('NFD').replace(/\p{M}/gu, '').replace(/đ/gi, 'd').toLowerCase()

/** The tree, flattened top down. Closed departments only when already chosen. */
export function departmentTree(
  departments: Department[],
  chosen: string[] = [],
): DepartmentNode[] {
  const known = new Set(departments.map((d) => d.id))
  const walk = (parentId: string | null, depth: number, ancestors: string[]): DepartmentNode[] =>
    departments
      .filter((d) => (d.parentId && known.has(d.parentId) ? d.parentId : null) === parentId)
      .flatMap((department) => [
        { department, depth, ancestors },
        ...walk(department.id, depth + 1, [...ancestors, department.id]),
      ])
  return walk(null, 0, []).filter(
    ({ department }) => department.isActive || chosen.includes(department.id),
  )
}
