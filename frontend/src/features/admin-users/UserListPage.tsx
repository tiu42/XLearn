import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { Download, UserPlus } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { FilterMenu } from '@/components/app/FilterMenu'
import { PageHeader } from '@/components/app/PageHeader'
import { Pagination } from '@/components/app/Pagination'
import { Person } from '@/components/app/Person'
import { StatCards } from '@/components/app/StatCards'
import { Pill } from '@/components/app/course/Pill'
import { SearchBox } from '@/components/app/course/Toolbar'
import { Button } from '@/components/ui/button'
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

const STATUSES = [
  { value: 'ACTIVE', label: 'Hoạt động' },
  { value: 'DISABLED', label: 'Vô hiệu hóa' },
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

/** SCR-A02 Người dùng (UC-22), Figma 353:19471. */
export function UserListPage({ search, onSearchChange }: Props) {
  const pager = useCursorPager(JSON.stringify(search))
  const query = useQuery(usersQuery(usersParams(search, pager.cursor)))
  const departments = useQuery(departmentsQuery)
  const jobTitles = useQuery(jobTitlesQuery)
  const users = query.data?.items
  const counts = query.data?.counts
  const filtered = Boolean(
    search.q || search.department || search.jobTitle || search.role || search.status,
  )

  let results
  if (query.isError && !users) {
    results = (
      <div className="border-t p-5">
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
    results = <p className="border-t px-5 py-10 text-center text-sm text-muted-foreground">Đang tải…</p>
  } else if (users.length === 0 && pager.page === 1) {
    results = (
      <div className="border-t p-5">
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
      <>
        <div className="overflow-x-auto">
          <table
            aria-busy={query.isPlaceholderData}
            className={cn('w-full min-w-[960px]', query.isPlaceholderData && 'opacity-60')}
          >
            <thead className="bg-subtle">
              <tr>
                <th className={HEAD}>Người dùng</th>
                <th className={cn(HEAD, 'w-[180px]')}>Phòng ban</th>
                <th className={cn(HEAD, 'w-[170px]')}>Chức danh</th>
                <th className={cn(HEAD, 'w-[200px]')}>Vai trò</th>
                <th className={cn(HEAD, 'w-[120px]')}>Trạng thái</th>
                <th className={cn(HEAD, 'w-[150px]')}>Đăng nhập gần nhất</th>
              </tr>
            </thead>
            <tbody>
              {users.map((user) => (
                <tr key={user.id} className="border-t hover:bg-subtle/60">
                  <td className={cn(CELL, 'max-w-0')}>
                    <Link
                      to="/admin/users/$userId"
                      params={{ userId: user.id }}
                      className="block rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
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
        </div>
        <div className="border-t px-5 pb-4 [&>nav]:mt-0 [&>nav]:border-t-0">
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
        </div>
      </>
    )
  }

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <PageHeader
          title="Người dùng"
          description={
            counts
              ? `${counts.all.toLocaleString('vi-VN')} tài khoản · vai trò Learner, Instructor, Quản lý đào tạo, Admin`
              : 'Tài khoản đăng nhập bằng email và mật khẩu'
          }
        />
        <div className="flex gap-3">
          <Button asChild variant="outline" size="m" className="border-input bg-surface">
            <Link to="/admin/users/import">
              Nhập từ Excel
              <Download aria-hidden />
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
      <StatCards
        cards={[
          { label: 'Tất cả', value: counts?.all, caption: 'Tài khoản khớp bộ lọc' },
          { label: 'Đang hoạt động', value: counts?.active, caption: 'Đăng nhập được' },
          { label: 'Vô hiệu hóa', value: counts?.disabled, caption: 'Giữ lại lịch sử học' },
          { label: 'Chưa có phòng ban', value: counts?.noDepartment, caption: 'Cần cập nhật' },
        ]}
      />
      <section aria-label="Danh sách người dùng" className="overflow-hidden rounded-2xl border bg-card">
        <div className="flex flex-wrap items-center gap-3 px-5 py-4">
          <SearchBox
            value={search.q ?? ''}
            placeholder="Tìm tên, email, mã nhân viên…"
            className="sm:w-[280px]"
            onChange={(q) => onSearchChange({ q: q || undefined })}
          />
          <div className="ml-auto flex flex-wrap gap-3">
            <FilterMenu
              label="Phòng ban"
              options={departmentTree(departments.data ?? []).map((n) => ({
                value: n.department.id,
                label: '– '.repeat(n.depth) + n.department.name,
              }))}
              value={search.department}
              onChange={(department) => onSearchChange({ department })}
            />
            <FilterMenu
              label="Chức danh"
              options={(jobTitles.data ?? []).map((j) => ({ value: j.id, label: j.name }))}
              value={search.jobTitle}
              onChange={(jobTitle) => onSearchChange({ jobTitle })}
            />
            <FilterMenu
              label="Vai trò"
              options={[...ROLES]}
              value={search.role}
              onChange={(role) => onSearchChange({ role })}
            />
            <FilterMenu
              label="Trạng thái"
              options={[...STATUSES]}
              value={search.status}
              onChange={(status) => onSearchChange({ status })}
            />
          </div>
        </div>
        {results}
      </section>
    </>
  )
}
