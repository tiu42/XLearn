import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { Plus } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { FramePage, ListFrame, STICKY_HEAD } from '@/components/app/FramePage'
import { PageHeader } from '@/components/app/PageHeader'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { TableSkeleton } from '@/components/app/TableSkeleton'
import { Pill } from '@/components/app/course/Pill'
import { SearchBox } from '@/components/app/course/Toolbar'
import { Button } from '@/components/ui/button'
import { jobTitlesQuery } from '@/features/admin-users/api'
import { departmentsQuery } from '@/features/authoring/api'
import { cn } from '@/lib/utils'

import { groupsQuery, type UserGroupType } from './api'
import { criteriaLabel, usageLabel } from './format'

const TABS: { value: UserGroupType | undefined; label: string }[] = [
  { value: undefined, label: 'Tất cả' },
  { value: 'STATIC', label: 'Tĩnh' },
  { value: 'DYNAMIC', label: 'Động' },
]

const HEAD = 'px-3 py-2.5 text-left text-xs font-medium text-muted-foreground first:pl-5 last:pr-5'
const CELL = 'px-3 py-3 align-middle text-sm leading-[21px] first:pl-5 last:pr-5'

export function TypePill({ type }: { type: UserGroupType }) {
  return type === 'STATIC' ? <Pill>Tĩnh</Pill> : <Pill tone="warning">Động</Pill>
}

/** SCR-A13 Nhóm người dùng (UC-22 step 5), Figma 354:20684. */
export function GroupListPage() {
  const [q, setQ] = useState('')
  const [type, setType] = useState<UserGroupType | undefined>(undefined)
  const all = useQuery(groupsQuery({ q: q.trim() || undefined }))
  const departments = useQuery(departmentsQuery)
  const jobTitles = useQuery(jobTitlesQuery)
  const groups = all.data?.filter((g) => !type || g.type === type)
  const count = (t?: UserGroupType) => all.data?.filter((g) => !t || g.type === t).length

  const createButton = (
    <Button asChild size="m">
      <Link to="/admin/groups/new">
        <Plus aria-hidden />
        Tạo nhóm
      </Link>
    </Button>
  )

  let results
  if (all.isError && !all.data) {
    results = (
      <div className="p-5">
        <EmptyState
          title="Không tải được nhóm"
          description="Kiểm tra kết nối mạng rồi thử lại."
          action={
            <Button size="m" onClick={() => void all.refetch()}>
              Thử lại
            </Button>
          }
        />
      </div>
    )
  } else if (!groups) {
    results = <TableSkeleton label="Đang tải danh sách nhóm" />
  } else if (groups.length === 0) {
    results = (
      <div className="p-5">
        {q || type ? (
          <EmptyState
            title="Không có nhóm phù hợp"
            description="Thử từ khóa hoặc loại nhóm khác."
          />
        ) : (
          <EmptyState
            title="Chưa có nhóm nào"
            description="Tạo nhóm để chỉ định khóa học và gán thí sinh cho nhiều người một lần."
            action={createButton}
          />
        )}
      </div>
    )
  } else {
    results = (
      <table
        aria-busy={all.isPlaceholderData}
        className={cn(
          'w-full min-w-[760px]',
          all.isPlaceholderData && 'opacity-60 transition-opacity',
        )}
      >
        <thead className={STICKY_HEAD}>
          <tr>
            <th className={HEAD}>Nhóm</th>
            <th className={cn(HEAD, 'w-[110px]')}>Loại</th>
            <th className={cn(HEAD, 'w-[130px]')}>Thành viên</th>
            <th className={cn(HEAD, 'w-[200px]')}>Đang dùng ở</th>
          </tr>
        </thead>
        <tbody>
          {groups.map((g) => (
            <tr key={g.id} className="relative border-t transition-colors hover:bg-muted/50">
              <td className={cn(CELL, 'max-w-0')}>
                {/* Covers the row, so the whole row opens the group with one link to tab to. */}
                <Link
                  to="/admin/groups/$groupId"
                  params={{ groupId: g.id }}
                  className="block scroll-mt-14 outline-none after:absolute after:inset-0 focus-visible:after:ring-3 focus-visible:after:ring-ring/50 focus-visible:after:ring-inset"
                >
                  <span className="block truncate font-semibold">{g.name}</span>
                  <span className="block truncate text-[13px] leading-5 text-muted-foreground">
                    {criteriaLabel(g.criteria, departments.data ?? [], jobTitles.data ?? [])}
                  </span>
                </Link>
              </td>
              <td className={CELL}>
                <TypePill type={g.type} />
              </td>
              <td className={CELL}>{g.memberCount}</td>
              <td className={CELL}>{usageLabel(g.usage)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    )
  }

  return (
    <FramePage className="min-h-[520px]">
      <div className="flex flex-wrap items-start justify-between gap-x-4">
        <PageHeader
          title="Nhóm người dùng"
          description="Nhóm dùng để chỉ định khóa học và gán thí sinh kỳ thi"
        />
        <div className="mb-6">{createButton}</div>
      </div>
      <ListFrame
        label="Danh sách nhóm"
        scrollKey={`${type ?? ''}:${q}`}
        toolbar={
          <>
            <SearchBox value={q} placeholder="Tìm nhóm…" onChange={setQ} />
            <SegmentedControl
              label="Loại nhóm"
              options={TABS.map((tab) => ({
                ...tab,
                content: (
                  <>
                    {tab.label}
                    <span className="text-xs font-medium text-muted-foreground">
                      {count(tab.value)}
                    </span>
                  </>
                ),
              }))}
              value={type}
              onChange={setType}
              itemClassName="gap-2 px-3 text-sm font-medium aria-pressed:font-semibold"
            />
          </>
        }
      >
        {results}
      </ListFrame>
    </FramePage>
  )
}
