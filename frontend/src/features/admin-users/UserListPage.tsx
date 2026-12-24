import { useId } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { FileSpreadsheet, UserPlus } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { FramePage, ListFrame, STICKY_HEAD } from '@/components/app/FramePage'
import { PageHeader } from '@/components/app/PageHeader'
import { Pagination } from '@/components/app/Pagination'
import { Person } from '@/components/app/Person'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { TableSkeleton } from '@/components/app/TableSkeleton'
import { Pill } from '@/components/app/course/Pill'
import { FilterButton, FilterGroup, SearchBox } from '@/components/app/course/Toolbar'
import { Button } from '@/components/ui/button'
import { Select } from '@/components/ui/select'
import { FormField } from '@/features/auth/FormField'
import { departmentsQuery } from '@/features/authoring/api'
import { departmentTree } from '@/features/authoring/departments'
import { useCursorPager } from '@/lib/use-cursor-pager'
import { cn } from '@/lib/utils'

import {
  jobTitlesQuery,
  ROLE_LABELS,
  usersParams,
  usersQuery,
  USERS_PAGE_SIZE,
  type AdminUserRow,
} from './api'
import { loginLabel } from './format'
import type { UsersSearch } from './search'

const HEAD = 'px-3 py-2.5 text-left text-xs font-medium text-muted-foreground first:pl-5 last:pr-5'
const CELL = 'px-3 py-3 align-middle text-sm leading-[21px] first:pl-5 last:pr-5'

const ROLES = [
  { value: 'LEARNER', label: 'Chỉ Learner' },
  { value: 'INSTRUCTOR', label: 'Instructor' },
  { value: 'TRAINING_MANAGER', label: 'Quản lý đào tạo' },
  { value: 'ADMIN', label: 'Admin' },
] as const

const MISSING = [
  { value: 'DEPARTMENT', label: 'Chưa có phòng ban' },
  { value: 'LOGIN', label: 'Chưa từng đăng nhập' },
] as const

const TABS = [
  { status: undefined, label: 'Tất cả', count: 'all' },
  { status: 'ACTIVE', label: 'Hoạt động', count: 'active' },
  { status: 'DISABLED', label: 'Vô hiệu hóa', count: 'disabled' },
] as const

export function StatusPill({ status }: { status: AdminUserRow['status'] }) {
  return status === 'ACTIVE' ? (
    <Pill tone="success">Hoạt động</Pill>
  ) : (
    <Pill>Vô hiệu hóa</Pill>
  )
}

export function RolePills({ roles }: { roles: AdminUserRow['roles'] }) {
  return (
    <span className="flex flex-wrap gap-1.5">
      <Pill>Learner</Pill>
      {roles.map((role) => (
        <Pill key={role} tone="brand">
          {ROLE_LABELS[role]}
        </Pill>
      ))}
    </span>
  )
}

type Props = {
  search: UsersSearch
  onSearchChange: (patch: Partial<UsersSearch>) => void
}

/** SCR-A02 Người dùng (UC-22). Figma 353:19471, laid out like the lists of the teaching space. */
export function UserListPage({ search, onSearchChange }: Props) {
  const id = useId()
  const pager = useCursorPager(JSON.stringify(search))
  const query = useQuery(usersQuery(usersParams(search, pager.cursor)))
  const departments = useQuery(departmentsQuery)
  const jobTitles = useQuery(jobTitlesQuery)
  const users = query.data?.items
  const counts = query.data?.counts
  const filtered = Boolean(
    search.q ||
    search.department ||
    search.jobTitle ||
    search.role ||
    search.status ||
    search.missing,
  )

  let results
  let footer
  if (query.isError && !users) {
    results = (
      <div className="p-5">
        <EmptyState
          title="Không tải được danh sách người dùng"
          description="Kiểm tra kết nối mạng rồi thử lại."
          action={
            <Button size="m" onClick={() => void query.refetch()}>
              Thử lại
            </Button>
          }
        />
      </div>
    )
  } else if (!users) {
    results = <TableSkeleton label="Đang tải danh sách người dùng" />
  } else if (users.length === 0 && pager.page === 1) {
    results = (
      <div className="p-5">
        <EmptyState
          title={filtered ? 'Không có người dùng phù hợp' : 'Chưa có người dùng'}
          description={
            filtered
              ? 'Thử từ khóa khác hoặc bỏ bớt bộ lọc.'
              : 'Thêm từng người hoặc nhập danh sách nhân sự từ Excel.'
          }
          action={
            filtered ? (
              <Button
                variant="outline"
                size="m"
                className="bg-surface"
                onClick={() =>
                  onSearchChange({
                    q: undefined,
                    department: undefined,
                    jobTitle: undefined,
                    role: undefined,
                    status: undefined,
                    missing: undefined,
                  })
                }
              >
                Xóa bộ lọc
              </Button>
            ) : undefined
          }
        />
      </div>
    )
  } else {
    const nextCursor = query.data?.page.nextCursor
    results = (
      <table
        aria-busy={query.isPlaceholderData}
        className={cn(
          'w-full min-w-[960px]',
          query.isPlaceholderData && 'opacity-60 transition-opacity',
        )}
      >
        <thead className={STICKY_HEAD}>
          <tr>
            <th className={HEAD}>Người dùng</th>
            <th className={cn(HEAD, 'w-[180px]')}>Phòng ban</th>
            <th className={cn(HEAD, 'w-[156px]')}>Chức danh</th>
            <th className={cn(HEAD, 'w-[200px]')}>Vai trò</th>
            <th className={cn(HEAD, 'w-[120px]')}>Trạng thái</th>
            <th className={cn(HEAD, 'w-[164px]')}>Đăng nhập gần nhất</th>
          </tr>
        </thead>
        <tbody>
          {users.map((user) => (
            <tr key={user.id} className="relative border-t transition-colors hover:bg-muted/50">
              <td className={cn(CELL, 'max-w-0')}>
                {/* Covers the row, so the whole row opens the user with one link to tab to. */}
                <Link
                  to="/admin/users/$userId"
                  params={{ userId: user.id }}
                  className="block scroll-mt-14 outline-none after:absolute after:inset-0 focus-visible:after:ring-3 focus-visible:after:ring-ring/50 focus-visible:after:ring-inset"
                >
                  <Person name={user.fullName}>
                    {[user.email, user.employeeCode].filter(Boolean).join(' · ')}
                  </Person>
                </Link>
              </td>
              <td className={CELL}>{user.departmentName ?? '—'}</td>
              <td className={CELL}>{user.jobTitleName ?? '—'}</td>
              <td className={CELL}>
                <RolePills roles={user.roles} />
              </td>
              <td className={CELL}>
                <StatusPill status={user.status} />
              </td>
              <td className={cn(CELL, 'text-[13px] text-muted-foreground')}>
                {loginLabel(user.lastLoginAt)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    )
    footer = (
      <Pagination
        page={pager.page}
        pageSize={USERS_PAGE_SIZE}
        shown={users.length}
        totalCount={query.data?.totalCount ?? 0}
        unit="người dùng"
        busy={query.isPlaceholderData}
        onPrevious={pager.page > 1 ? pager.previous : undefined}
        onNext={nextCursor ? () => pager.next(nextCursor) : undefined}
      />
    )
  }

  return (
    <FramePage className="min-h-[520px]">
      <div className="flex flex-wrap items-start justify-between gap-x-4">
        <PageHeader
          title="Người dùng"
          description={
            // The counts follow the filters, so this one is told of the whole list only.
            counts?.noDepartment && !filtered
              ? `Tài khoản đăng nhập bằng email và mật khẩu · ${counts.noDepartment.toLocaleString('vi-VN')} người chưa có phòng ban`
              : 'Tài khoản đăng nhập bằng email và mật khẩu'
          }
        />
        <div className="mb-6 flex gap-3">
          <Button asChild variant="outline" size="m" className="border-input bg-surface">
            <Link to="/admin/users/import">
              <FileSpreadsheet aria-hidden />
              Nhập từ Excel
            </Link>
          </Button>
          <Button asChild size="m">
            <Link to="/admin/users/new">
              <UserPlus aria-hidden />
              Thêm người dùng
            </Link>
          </Button>
        </div>
      </div>
      <ListFrame
        label="Danh sách người dùng"
        scrollKey={`${pager.page}:${JSON.stringify(search)}`}
        footer={footer}
        toolbar={
          <>
            <SearchBox
              value={search.q ?? ''}
              placeholder="Tìm tên, email, mã nhân viên…"
              onChange={(q) => onSearchChange({ q: q || undefined })}
            />
            <SegmentedControl
              label="Trạng thái tài khoản"
              options={TABS.map((tab) => ({
                value: tab.status,
                label: tab.label,
                content: (
                  <>
                    {tab.label}
                    <span className="text-xs font-medium text-muted-foreground">
                      {counts?.[tab.count]}
                    </span>
                  </>
                ),
              }))}
              value={search.status}
              onChange={(status) => onSearchChange({ status })}
              itemClassName="gap-2 px-3 text-sm font-medium aria-pressed:font-semibold"
            />
            <div className="ml-auto">
              <FilterButton
                activeCount={
                  [search.department, search.jobTitle, search.role, search.missing].filter(Boolean)
                    .length
                }
                onClear={() =>
                  onSearchChange({
                    department: undefined,
                    jobTitle: undefined,
                    role: undefined,
                    missing: undefined,
                  })
                }
              >
                <FormField id={`${id}-department`} label="Phòng ban">
                  <Select
                    // Drawn again once the options are there, or the chosen one would not show.
                    key={departments.data ? 'ready' : 'loading'}
                    id={`${id}-department`}
                    value={search.department ?? ''}
                    onChange={(e) => onSearchChange({ department: e.target.value || undefined })}
                  >
                    <option value="">Tất cả phòng ban</option>
                    {departmentTree(departments.data ?? []).map((n) => (
                      <option key={n.department.id} value={n.department.id}>
                        {'– '.repeat(n.depth) + n.department.name}
                      </option>
                    ))}
                  </Select>
                </FormField>
                <FormField id={`${id}-job-title`} label="Chức danh">
                  <Select
                    key={jobTitles.data ? 'ready' : 'loading'}
                    id={`${id}-job-title`}
                    value={search.jobTitle ?? ''}
                    onChange={(e) => onSearchChange({ jobTitle: e.target.value || undefined })}
                  >
                    <option value="">Tất cả chức danh</option>
                    {(jobTitles.data ?? []).map((j) => (
                      <option key={j.id} value={j.id}>
                        {j.name}
                      </option>
                    ))}
                  </Select>
                </FormField>
                <FilterGroup
                  label="Vai trò"
                  options={[...ROLES]}
                  value={search.role}
                  onChange={(role) => onSearchChange({ role })}
                />
                <FilterGroup
                  label="Cần bổ sung"
                  options={[...MISSING]}
                  value={search.missing}
                  onChange={(missing) => onSearchChange({ missing })}
                />
              </FilterButton>
            </div>
          </>
        }
      >
        {results}
      </ListFrame>
    </FramePage>
  )
}
