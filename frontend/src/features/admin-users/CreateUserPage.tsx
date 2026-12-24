import { useId, useState } from 'react'
import { Link, useNavigate } from '@tanstack/react-router'
import { Download, RefreshCw } from 'lucide-react'

import { Breadcrumb } from '@/components/app/Breadcrumb'
import { PageHeader } from '@/components/app/PageHeader'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { FormField } from '@/features/auth/FormField'
import { SaveFailedToast } from '@/features/authoring/SaveFailedToast'
import { useSaveFailure } from '@/features/authoring/use-save-failure'
import { ApiError, PASSWORD_RULE_MESSAGES } from '@/lib/problem'

import { useCreateUser, type StoredRole } from './api'
import './history'
import { randomPassword } from './format'
import { TEMPLATE_URL } from './read-users-file'
import { EMPTY_PROFILE, profileProblems, serverProblem, toUpdate, type Profile } from './profile'
import { Card, RoleChoices, UserFields } from './UserFields'
import { UserTabs } from './UserTabs'

/** SCR-A02 "Thêm người dùng", Figma 353:20295. */
export function CreateUserPage() {
  const id = useId()
  const navigate = useNavigate()
  const create = useCreateUser()
  const [profile, setProfile] = useState<Profile>(EMPTY_PROFILE)
  const [password, setPassword] = useState(randomPassword)
  const [roles, setRoles] = useState<StoredRole[]>([])
  const [tried, setTried] = useState(false)
  const { failure, clear, showError } = useSaveFailure()

  const local = tried ? profileProblems(profile) : {}
  const problems = {
    ...local,
    email: local.email ?? serverProblem(create.error, 'email'),
    employeeCode: serverProblem(create.error, 'employeeCode'),
    departmentId: serverProblem(create.error, 'departmentId'),
    jobTitleId: serverProblem(create.error, 'jobTitleId'),
  }
  const passwordProblem =
    tried && password.length < 12
      ? PASSWORD_RULE_MESSAGES.TOO_SHORT
      : create.error instanceof ApiError
        ? create.error
            .fieldErrors('password')
            .map((e) => PASSWORD_RULE_MESSAGES[e.code] ?? e.message)[0]
        : undefined

  const submit = () => {
    setTried(true)
    clear()
    if (Object.keys(profileProblems(profile)).length || password.length < 12) return
    create.mutate(
      { ...toUpdate(profile), password, roles },
      {
        onSuccess: (user) =>
          void navigate({
            to: '/admin/users/$userId',
            params: { userId: user.id },
            state: { userCreated: true },
          }),
        onError: (error) => showError(error),
      },
    )
  }

  return (
    <form
      noValidate
      onSubmit={(e) => {
        e.preventDefault()
        submit()
      }}
    >
      <SaveFailedToast failure={failure} title="Chưa tạo được tài khoản" onClose={clear} />
      <Breadcrumb parent={<Link to="/admin/users">Người dùng</Link>} current="Thêm người dùng" />
      <PageHeader
        title="Thêm người dùng"
        description="Tạo tài khoản đăng nhập bằng email và mật khẩu"
      />
      <UserTabs
        actions={
          <>
            <Button asChild variant="outline" size="m" className="border-input bg-surface">
              <Link to="/admin/users">Hủy</Link>
            </Button>
            <Button type="submit" size="m" disabled={create.isPending}>
              {create.isPending ? 'Đang tạo…' : 'Tạo tài khoản'}
            </Button>
          </>
        }
      />
      <div className="grid items-start gap-5 lg:grid-cols-[1fr_320px]">
        <Card title="Thông tin tài khoản">
          <div className="flex flex-col gap-4">
            <UserFields
              value={profile}
              onChange={(patch) => setProfile((p) => ({ ...p, ...patch }))}
              problems={problems}
              required
            />
            <FormField
              id={`${id}-password`}
              label="Mật khẩu ban đầu *"
              error={passwordProblem}
              hint="Ít nhất 12 ký tự, không chứa email hay từ dễ đoán. Người dùng đổi mật khẩu ở lần đăng nhập đầu."
            >
              <div className="flex gap-2">
                <Input
                  id={`${id}-password`}
                  value={password}
                  maxLength={128}
                  autoComplete="new-password"
                  spellCheck={false}
                  className="font-mono"
                  aria-invalid={Boolean(passwordProblem)}
                  onChange={(e) => setPassword(e.target.value)}
                />
                <Button
                  type="button"
                  variant="outline"
                  size="m"
                  className="border-input bg-surface"
                  onClick={() => setPassword(randomPassword())}
                >
                  <RefreshCw aria-hidden />
                  Tạo ngẫu nhiên
                </Button>
              </div>
            </FormField>
            <div className="flex flex-col gap-2">
              <span className="text-sm font-semibold">Vai trò</span>
              <RoleChoices value={roles} onChange={setRoles} compact />
            </div>
          </div>
        </Card>
        <div className="flex flex-col gap-5">
          <Card title="Bàn giao tài khoản">
            <p className="text-[13px] leading-5 text-muted-foreground">
              Hệ thống không gửi email. Hãy bàn giao email và mật khẩu ban đầu cho nhân viên; nhân
              viên tự đổi mật khẩu ở lần đăng nhập đầu.
            </p>
          </Card>
          <Card title="Nhập nhiều người">
            <p className="mb-3 text-[13px] leading-5 text-muted-foreground">
              Dùng tab “Nhập từ Excel” với tệp mẫu: họ tên, email, mã nhân viên, mã phòng ban, mã
              chức danh, vai trò, trạng thái, mật khẩu ban đầu.
            </p>
            <Button asChild variant="outline" size="s" className="border-input bg-surface">
              <a href={TEMPLATE_URL} download>
                <Download aria-hidden />
                Tải tệp mẫu
              </a>
            </Button>
          </Card>
        </div>
      </div>
    </form>
  )
}
