import type { Ref } from 'react'
import { useQuery } from '@tanstack/react-query'

import { Checkbox } from '@/components/ui/checkbox'

import { departmentsQuery, type Department } from './api'

type Node = { department: Department; depth: number; ancestors: string[] }

/** The tree, flattened top down. Closed departments only when already chosen. */
function flatten(departments: Department[], chosen: string[]): Node[] {
  const known = new Set(departments.map((d) => d.id))
  const walk = (parentId: string | null, depth: number, ancestors: string[]): Node[] =>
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

/** Choosing a department covers the ones below it (Q-13), shown ticked and locked. */
export function DepartmentPicker({
  ref,
  value,
  onChange,
  invalid,
  describedBy,
}: {
  /** Focused when the form is sent without a department. */
  ref?: Ref<HTMLDivElement>
  value: string[]
  onChange: (value: string[]) => void
  invalid?: boolean
  describedBy?: string
}) {
  const query = useQuery(departmentsQuery)
  if (!query.data) {
    return (
      <p className="text-[13px] leading-5 text-muted-foreground">
        {query.isError ? 'Không tải được danh sách phòng ban.' : 'Đang tải phòng ban…'}
      </p>
    )
  }
  const nodes = flatten(query.data, value)

  function toggle({ department }: Node, checked: boolean) {
    if (!checked) return onChange(value.filter((id) => id !== department.id))
    const covered = new Set(
      nodes.filter((n) => n.ancestors.includes(department.id)).map((n) => n.department.id),
    )
    onChange([...value.filter((id) => !covered.has(id)), department.id])
  }

  return (
    <div
      ref={ref}
      tabIndex={-1}
      role="group"
      aria-label="Phòng ban được tự đăng ký"
      aria-describedby={describedBy}
      data-invalid={invalid || undefined}
      className="flex max-h-64 flex-col overflow-y-auto rounded-[10px] border border-input p-1.5 outline-none focus:ring-3 focus:ring-ring/50 data-invalid:border-destructive"
    >
      {nodes.map((node) => {
        const { id, name, isActive } = node.department
        const covered = node.ancestors.some((ancestor) => value.includes(ancestor))
        return (
          <label
            key={id}
            style={{ paddingLeft: 8 + node.depth * 20 }}
            className="flex items-center gap-2.5 rounded-md py-1.5 pr-2 text-sm hover:bg-muted has-disabled:text-muted-foreground"
          >
            <Checkbox
              checked={covered || value.includes(id)}
              disabled={covered}
              onCheckedChange={(checked) => toggle(node, checked === true)}
            />
            <span>
              {name}
              {isActive ? null : ' (ngừng hoạt động)'}
            </span>
          </label>
        )
      })}
    </div>
  )
}
