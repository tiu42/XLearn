import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { ChevronRight, Plus } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { Pill } from '@/components/app/course/Pill'
import { SearchBox } from '@/components/app/course/Toolbar'
import { Button } from '@/components/ui/button'
import { jobTitlesQuery } from '@/features/admin-users/api'
import { departmentsQuery } from '@/features/authoring/api'
import { cn } from '@/lib/utils'

import { groupsQuery, type UserGroupType } from './api'
import { criteriaLabel, usageLabel } from './format'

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

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <PageHeader
          title="Nhóm người dùng"
          description="Nhóm dùng để chỉ định khóa học và gán thí sinh kỳ thi"
        />
        <Button asChild size="m">
          <Link to="/admin/groups/new">
            <Plus aria-hidden />
            Tạo nhóm
          </Link>
        </Button>
      </div>
      <section aria-label="Danh sách nhóm" className="overflow-hidden rounded-2xl border bg-card">
        <div className="flex flex-wrap items-center gap-3 px-5 py-4">
          <SearchBox value={q} placeholder="Tìm nhóm…" className="sm:w-[240px]" onChange={setQ} />
          <SegmentedControl
            label="Loại nhóm"
            options={[
              { value: undefined, label: 'Tất cả' },
              { value: 'STATIC' as const, label: 'Tĩnh' },
              { value: 'DYNAMIC' as const, label: 'Động' },
            ].map((o) => ({
              ...o,
              content: (
                <>
                  {o.label}
                  <span className="text-xs font-medium text-muted-foreground">{count(o.value)}</span>
                </>
              ),
            }))}
            value={type}
            onChange={setType}
            itemClassName="gap-2 px-3 text-sm font-medium aria-pressed:font-semibold"
          />
        </div>
        {all.isError ? (
          <div className="border-t p-5">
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
        ) : !groups?.length ? (
          <p className="border-t px-5 py-10 text-center text-sm text-muted-foreground">
            {all.isPending ? 'Đang tải…' : q ? 'Không có nhóm phù hợp.' : 'Chưa có nhóm nào.'}
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className={cn('w-full min-w-[760px]', all.isPlaceholderData && 'opacity-60')}>
              <thead className="bg-subtle">
                <tr>
                  <th className={HEAD}>Nhóm</th>
                  <th className={cn(HEAD, 'w-[90px]')}>Loại</th>
                  <th className={cn(HEAD, 'w-[110px]')}>Thành viên</th>
                  <th className={cn(HEAD, 'w-[170px]')}>Đang dùng ở</th>
                  <th className={cn(HEAD, 'w-[48px]')}>
                    <span className="sr-only">Mở</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {groups.map((g) => (
                  <tr key={g.id} className="border-t hover:bg-subtle/60">
                    <td className={cn(CELL, 'max-w-0')}>
                      <Link
                        to="/admin/groups/$groupId"
                        params={{ groupId: g.id }}
                        className="block rounded-sm outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
                      >
                        <span className="block truncate font-semibold">{g.name}</span>
                        <span className="block truncate text-[13px] text-muted-foreground">
                          {criteriaLabel(g.criteria, departments.data ?? [], jobTitles.data ?? [])}
                        </span>
                      </Link>
                    </td>
                    <td className={CELL}>
                      <TypePill type={g.type} />
                    </td>
                    <td className={CELL}>{g.memberCount}</td>
                    <td className={CELL}>{usageLabel(g.usage)}</td>
                    <td className={CELL}>
                      <Link
                        to="/admin/groups/$groupId"
                        params={{ groupId: g.id }}
                        aria-label={`Mở nhóm ${g.name}`}
                      >
                        <ChevronRight aria-hidden className="size-4 text-muted-foreground" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  )
}
