import { useQuery } from '@tanstack/react-query'

import { Checkbox } from '@/components/ui/checkbox'

import { groupsQuery } from './api'

/**
 * User groups (UC-22) to tick, for assigning a course or choosing exam candidates. Few groups
 * exist, so all are listed; a dynamic group's count is its members now.
 */
export function GroupPicker({
  value,
  onChange,
  disabled,
  max = 50,
}: {
  value: string[]
  onChange: (value: string[]) => void
  disabled?: boolean
  max?: number
}) {
  const query = useQuery(groupsQuery())
  if (!query.data) {
    return (
      <p className="text-[13px] leading-5 text-muted-foreground">
        {query.isError ? 'Không tải được nhóm người dùng.' : 'Đang tải nhóm…'}
      </p>
    )
  }
  if (!query.data.length) {
    return (
      <p className="text-[13px] leading-5 text-muted-foreground">
        Chưa có nhóm người dùng nào. Quản trị viên tạo nhóm ở mục Nhóm người dùng.
      </p>
    )
  }
  return (
    <fieldset disabled={disabled} className="flex min-w-0 flex-col">
      <legend className="sr-only">Nhóm người dùng</legend>
      {query.data.map((group) => (
        <label
          key={group.id}
          className="flex items-center gap-2.5 rounded-md px-2 py-1.5 text-sm leading-[21px] hover:bg-muted"
        >
          <Checkbox
            checked={value.includes(group.id)}
            onCheckedChange={(on) =>
              onChange(
                on
                  ? [...value, group.id].slice(0, max)
                  : value.filter((id) => id !== group.id),
              )
            }
          />
          <span className="min-w-0 flex-1 truncate">{group.name}</span>
          <span className="text-[13px] text-muted-foreground">
            {group.type === 'DYNAMIC' ? 'Động · ' : ''}
            {group.memberCount} người
          </span>
        </label>
      ))}
    </fieldset>
  )
}
