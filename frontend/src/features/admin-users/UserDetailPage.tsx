import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useLocation } from '@tanstack/react-router'
import { CircleCheck } from 'lucide-react'

import { Breadcrumb } from '@/components/app/Breadcrumb'
import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { formatDay, vnDay } from '@/components/app/course/format'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { ApiError, errorMessage } from '@/lib/problem'

import { useEnableUser, userQuery, useSaveUser, type AdminUser, type StoredRole } from './api'
import { loginLabel } from './format'
import './history'
import { DisableDialog, ResetPasswordDialog } from './UserDialogs'
import { profileProblems, serverProblem, toUpdate, type Profile } from './profile'
import { Card, RoleChoices, UserFields } from './UserFields'
import { StatusPill } from './UserListPage'

/** SCR-A03 Chi tiết người dùng, Figma 353:19931. */
export function UserDetailPage({ userId }: { userId: string }) {
  const query = useQuery(userQuery(userId))
  if (query.data) return <UserDetail key={query.data.id} user={query.data} />
  if (!query.isError) {
    return <p className="py-10 text-center text-sm text-muted-foreground">Đang tải…</p>
  }
  const missing = query.error instanceof ApiError && [400, 404].includes(query.error.status)
  return (
    <EmptyState
      title={missing ? 'Không tìm thấy người dùng' : 'Không tải được người dùng'}
      description={missing ? 'Tài khoản không tồn tại.' : 'Kiểm tra kết nối mạng rồi thử lại.'}
      action={
        missing ? (
          <Button asChild size="m">
            <Link to="/admin/users">Người dùng</Link>
          </Button>
        ) : (
          <Button size="m" onClick={() => void query.refetch()}>
            Thử lại
          </Button>
        )
      }
    />
  )
}

const profileOf = (u: AdminUser): Profile => ({
  fullName: u.fullName,
  email: u.email,
  employeeCode: u.employeeCode ?? '',
  departmentId: u.departmentId ?? '',
  jobTitleId: u.jobTitleId ?? '',
})

function Row({ label, value, tone }: { label: string; value: string; tone?: 'danger' }) {
  return (
    <div className="flex justify-between gap-3 text-[13px] leading-5">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className={tone === 'danger' ? 'font-medium text-primary-700' : 'font-medium'}>
        {value}
      </dd>
    </div>
  )
}

function UserDetail({ user }: { user: AdminUser }) {
  const created = useLocation({ select: (l) => l.state.userCreated === true })
  const save = useSaveUser(user.id)
  const enable = useEnableUser(user.id)
  const [profile, setProfile] = useState<Profile>(() => profileOf(user))
  const [roles, setRoles] = useState<StoredRole[]>(user.roles)
  const [tried, setTried] = useState(false)
  const [dialog, setDialog] = useState<'password' | 'disable' | null>(null)
  const [notice, setNotice] = useState<string | null>(
    created ? 'Đã tạo tài khoản. Hãy bàn giao email và mật khẩu ban đầu cho nhân viên.' : null,
  )

  const saved = profileOf(user)
  const rolesChanged = [...roles].sort().join() !== [...user.roles].sort().join()
  const dirty = JSON.stringify(profile) !== JSON.stringify(saved) || rolesChanged
  const local = tried ? profileProblems(profile) : {}
  const problems = {
    ...local,
    email: local.email ?? serverProblem(save.error, 'email'),
    employeeCode: serverProblem(save.error, 'employeeCode'),
    departmentId: serverProblem(save.error, 'departmentId'),
    jobTitleId: serverProblem(save.error, 'jobTitleId'),
  }
  const generalError =
    save.error && !(save.error instanceof ApiError && save.error.problem?.errors?.length)
      ? errorMessage(save.error)
      : enable.error
        ? errorMessage(enable.error)
        : null

  const submit = () => {
    setTried(true)
    setNotice(null)
    if (Object.keys(profileProblems(profile)).length) return
    save.mutate(
      { profile: toUpdate(profile), roles: rolesChanged ? roles : undefined },
      {
        onSuccess: (next) => {
          setProfile(profileOf(next))
          setRoles(next.roles)
          setTried(false)
          setNotice('Đã lưu thay đổi.')
        },
      },
    )
  }

  const active = user.status === 'ACTIVE'
  const { learning } = user
  return (
    <form
      noValidate
      onSubmit={(e) => {
        e.preventDefault()
        submit()
      }}
    >
      <Breadcrumb parent={<Link to="/admin/users">Người dùng</Link>} current={user.fullName} />
      <div className="flex flex-wrap items-start justify-between gap-4">
        <PageHeader
          title={user.fullName}
          description={[
            user.email,
            user.employeeCode,
            `tạo ngày ${formatDay(vnDay(user.createdAt), true)}`,
          ]
            .filter(Boolean)
            .join(' · ')}
        />
        <div className="flex flex-wrap gap-3">
          <Button
            type="button"
            variant="outline"
            size="m"
            className="border-input bg-surface"
            onClick={() => setDialog('password')}
          >
            Cấp lại mật khẩu
          </Button>
          {active ? (
            <Button
              type="button"
              variant="outline"
              size="m"
              className="border-input bg-surface"
              onClick={() => setDialog('disable')}
            >
              Vô hiệu hóa
            </Button>
          ) : (
            <Button
              type="button"
              variant="outline"
              size="m"
              className="border-input bg-surface"
              disabled={enable.isPending}
              onClick={() => enable.mutate(undefined, { onSuccess: () => setNotice('Đã kích hoạt lại tài khoản.') })}
            >
              Kích hoạt lại
            </Button>
          )}
          <Button type="submit" size="m" disabled={!dirty || save.isPending}>
            {save.isPending ? 'Đang lưu…' : 'Lưu thay đổi'}
          </Button>
        </div>
      </div>
      {notice ? (
        <Alert variant="success" className="mb-5">
          <CircleCheck />
          <AlertDescription className="text-[13px] leading-5">{notice}</AlertDescription>
        </Alert>
      ) : null}
      {generalError ? (
        <p role="alert" className="mb-4 text-sm text-primary-700">
          {generalError}
        </p>
      ) : null}
      <div className="grid gap-5 lg:grid-cols-[1fr_320px]">
        <div className="flex flex-col gap-5">
          <Card title="Thông tin tài khoản">
            <UserFields
              value={profile}
              onChange={(patch) => setProfile((p) => ({ ...p, ...patch }))}
              problems={problems}
              current={{ departmentId: saved.departmentId, jobTitleId: saved.jobTitleId }}
            />
          </Card>
          <Card title="Vai trò">
            <p className="mb-3 text-[13px] leading-5 text-muted-foreground">
              Một người có thể giữ nhiều vai trò và chuyển không gian sau khi đăng nhập. Gỡ vai trò
              thì người đó bị đăng xuất để quyền mới có hiệu lực ngay.
            </p>
            <RoleChoices value={roles} onChange={setRoles} />
          </Card>
        </div>
        <div className="flex flex-col gap-5">
          <Card title="Trạng thái" aside={<StatusPill status={user.status} />}>
            <p className="text-[13px] leading-5 text-muted-foreground">
              {active
                ? user.mustChangePassword
                  ? 'Đang hoạt động. Người dùng phải đổi mật khẩu ở lần đăng nhập kế tiếp.'
                  : 'Đang hoạt động.'
                : `Vô hiệu hóa ${user.disabledAt ? formatDay(vnDay(user.disabledAt), true) : ''}${
                    user.disabledReason ? ` · ${user.disabledReason}` : ''
                  }. Lịch sử học được giữ lại.`}
            </p>
          </Card>
          <Card title="Đăng nhập">
            <dl className="flex flex-col gap-2.5">
              <Row label="Đăng nhập gần nhất" value={loginLabel(user.lastLoginAt)} />
              <Row label="Phiên đang hoạt động" value={`${user.activeSessions} thiết bị`} />
              <Row
                label="Đổi mật khẩu gần nhất"
                value={formatDay(vnDay(user.passwordChangedAt), true)}
              />
            </dl>
          </Card>
          <Card title="Học tập">
            <dl className="flex flex-col gap-2.5">
              <Row
                label="Khóa đang học"
                value={`${learning.active} (${learning.activeAssigned} chỉ định)`}
              />
              <Row label="Đã hoàn thành" value={`${learning.completed} khóa`} />
              <Row label="Chứng chỉ" value={String(learning.certificates)} />
              <Row
                label="Quá hạn"
                value={`${learning.overdue} khóa`}
                tone={learning.overdue ? 'danger' : undefined}
              />
            </dl>
          </Card>
        </div>
      </div>
      {dialog === 'password' ? (
        <ResetPasswordDialog
          user={user}
          onClose={() => setDialog(null)}
          onDone={(password) => {
            setDialog(null)
            setNotice(`Đã cấp lại mật khẩu: ${password}. Hãy bàn giao cho người dùng.`)
          }}
        />
      ) : null}
      {dialog === 'disable' ? (
        <DisableDialog user={user} onClose={() => setDialog(null)} />
      ) : null}
    </form>
  )
}
