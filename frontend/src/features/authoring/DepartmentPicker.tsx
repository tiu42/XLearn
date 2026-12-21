import type { Ref } from 'react'
import { useQuery } from '@tanstack/react-query'

import { Checkbox } from '@/components/ui/checkbox'
import { cn } from '@/lib/utils'

import { departmentsQuery } from './api'
import { departmentTree, plain, type DepartmentNode } from './departments'

/**
 * Choosing a department covers the ones below it (Q-13), shown ticked and locked, unless
 * `includeSub` is false.
 */
export function DepartmentPicker({
  ref,
  label,
  value,
  onChange,
  includeSub = true,
  q = '',
  showUsers = false,
  invalid,
  describedBy,
  className,
}: {
  /** Focused when the form is sent without a department. */
  ref?: Ref<HTMLDivElement>
  label: string
  value: string[]
  onChange: (value: string[]) => void
  includeSub?: boolean
  /** Shows only the departments whose name matches. */
  q?: string
  /** With how many people each has, the ones below included when they are covered. */
  showUsers?: boolean
  invalid?: boolean
  describedBy?: string
  className?: string
}) {
  const query = useQuery(departmentsQuery)
  if (!query.data) {
    return (
      <p className="text-[13px] leading-5 text-muted-foreground">
        {query.isError ? 'Không tải được danh sách phòng ban.' : 'Đang tải phòng ban…'}
      </p>
    )
  }
  const nodes = departmentTree(query.data, value)
  const wanted = plain(q.trim())
  const shown = wanted ? nodes.filter((n) => plain(n.department.name).includes(wanted)) : nodes
  const users = ({ department: { id, userCount } }: DepartmentNode) =>
    includeSub
      ? nodes.reduce(
          (sum, n) => sum + (n.ancestors.includes(id) ? n.department.userCount : 0),
          userCount,
        )
      : userCount

  function toggle({ department }: DepartmentNode, checked: boolean) {
    if (!checked) return onChange(value.filter((id) => id !== department.id))
    const covered = new Set(
      nodes.filter((n) => includeSub && n.ancestors.includes(department.id)).map((n) => n.department.id),
    )
    onChange([...value.filter((id) => !covered.has(id)), department.id])
  }

  return (
    <div
      ref={ref}
      tabIndex={-1}
      role="group"
      aria-label={label}
      aria-describedby={describedBy}
      data-invalid={invalid || undefined}
      className={cn(
        'flex max-h-64 flex-col overflow-y-auto rounded-[10px] border border-input p-1.5 outline-none focus:ring-3 focus:ring-ring/50 data-invalid:border-destructive',
        className,
      )}
    >
      {shown.length === 0 ? (
        <p className="px-2 py-6 text-center text-[13px] leading-5 text-muted-foreground">
          Không có phòng ban phù hợp.
        </p>
      ) : null}
      {shown.map((node) => {
        const { id, name, isActive } = node.department
        const covered = includeSub && node.ancestors.some((ancestor) => value.includes(ancestor))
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
            {showUsers ? (
              <span className="ml-auto text-[13px] whitespace-nowrap text-muted-foreground">
                {users(node)} người
              </span>
            ) : null}
          </label>
        )
      })}
    </div>
  )
}
