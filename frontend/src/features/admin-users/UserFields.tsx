import { useId, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'

import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { departmentsQuery } from '@/features/authoring/api'
import { departmentTree } from '@/features/authoring/departments'
import { FormField } from '@/features/auth/FormField'
import { cn } from '@/lib/utils'

import { jobTitlesQuery, type StoredRole } from './api'
import type { Profile } from './profile'

type Props = {
  value: Profile
  onChange: (patch: Partial<Profile>) => void
  /** Shown once the user tried to save. */
  problems: Partial<Record<keyof Profile, string>>
  /** The current ones stay choosable even when stopped. */
  current?: { departmentId: string; jobTitleId: string }
  required?: boolean
}

/** "Thông tin tài khoản" (Figma 353:19931, 353:20295). */
export function UserFields({ value, onChange, problems, current, required }: Props) {
  const id = useId()
  const departments = useQuery(departmentsQuery)
  const jobTitles = useQuery(jobTitlesQuery)
  const star = required ? ' *' : ''
  const field = (name: keyof Profile, label: string, input: ReactNode) => (
    <FormField id={`${id}-${name}`} label={label} error={problems[name]}>
      {input}
    </FormField>
  )
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      {field(
        'fullName',
        `Họ và tên${star}`,
        <Input
          id={`${id}-fullName`}
          value={value.fullName}
          maxLength={200}
          aria-invalid={Boolean(problems.fullName)}
          onChange={(e) => onChange({ fullName: e.target.value })}
        />,
      )}
      {field(
        'employeeCode',
        'Mã nhân viên',
        <Input
          id={`${id}-employeeCode`}
          value={value.employeeCode}
          maxLength={30}
          aria-invalid={Boolean(problems.employeeCode)}
          onChange={(e) => onChange({ employeeCode: e.target.value })}
        />,
      )}
      {field(
        'email',
        `Email đăng nhập${star}`,
        <Input
          id={`${id}-email`}
          type="email"
          value={value.email}
          maxLength={200}
          autoComplete="off"
          aria-invalid={Boolean(problems.email)}
          onChange={(e) => onChange({ email: e.target.value })}
        />,
      )}
      <div className="hidden sm:block" />
      {field(
        'departmentId',
        'Phòng ban',
        <Select
          id={`${id}-departmentId`}
          value={value.departmentId}
          aria-invalid={Boolean(problems.departmentId)}
          onChange={(e) => onChange({ departmentId: e.target.value })}
        >
          <option value="">Chưa có phòng ban</option>
          {departmentTree(departments.data ?? [], current ? [current.departmentId] : []).map(
            (n) => (
              <option
                key={n.department.id}
                value={n.department.id}
                disabled={!n.department.isActive}
              >
                {'\u00a0\u00a0'.repeat(n.depth) + n.department.name}
                {n.department.isActive ? '' : ' (ngưng dùng)'}
              </option>
            ),
          )}
        </Select>,
      )}
      {field(
        'jobTitleId',
        'Chức danh',
        <Select
          id={`${id}-jobTitleId`}
          value={value.jobTitleId}
          aria-invalid={Boolean(problems.jobTitleId)}
          onChange={(e) => onChange({ jobTitleId: e.target.value })}
        >
          <option value="">Chưa có chức danh</option>
          {(jobTitles.data ?? [])
            .filter((j) => j.isActive || j.id === current?.jobTitleId)
            .map((j) => (
              <option key={j.id} value={j.id} disabled={!j.isActive}>
                {j.name}
                {j.isActive ? '' : ' (ngưng dùng)'}
              </option>
            ))}
        </Select>,
      )}
    </div>
  )
}

const ROLE_CHOICES: { role: StoredRole | 'LEARNER'; label: string; description: string }[] = [
  {
    role: 'LEARNER',
    label: 'Learner',
    description: 'Học khóa được chỉ định hoặc tự đăng ký, làm quiz và kỳ thi',
  },
  {
    role: 'INSTRUCTOR',
    label: 'Instructor',
    description: 'Soạn nội dung khóa học, ngân hàng câu hỏi, đề thi và chấm bài khi được mời',
  },
  {
    role: 'TRAINING_MANAGER',
    label: 'Quản lý đào tạo',
    description: 'Tạo khóa học và kỳ thi, mời người soạn, chỉ định người học, xuất bản',
  },
  { role: 'ADMIN', label: 'Admin', description: 'Quản trị người dùng, tổ chức và hệ thống' },
]

/** "Vai trò": everyone is a Learner; the others are stored. */
export function RoleChoices({
  value,
  onChange,
  compact,
}: {
  value: StoredRole[]
  onChange: (roles: StoredRole[]) => void
  compact?: boolean
}) {
  const toggle = (role: StoredRole, on: boolean) =>
    onChange(on ? [...value.filter((r) => r !== role), role] : value.filter((r) => r !== role))
  return (
    <div className={cn(compact ? 'flex flex-wrap gap-x-6 gap-y-2' : 'flex flex-col gap-3')}>
      {ROLE_CHOICES.map(({ role, label, description }) => {
        const learner = role === 'LEARNER'
        const checked = learner || value.includes(role)
        return (
          <label
            key={role}
            className={cn(
              'flex items-start gap-3 text-sm',
              !compact && 'rounded-xl border px-4 py-3',
              !compact && checked && 'border-brand-border bg-brand-subtle',
            )}
          >
            <Checkbox
              className="mt-0.5"
              checked={checked}
              disabled={learner}
              onCheckedChange={(on) => !learner && toggle(role, on === true)}
            />
            <span>
              <span className="block font-semibold">{label}</span>
              {compact ? null : (
                <span className="text-[13px] leading-5 text-muted-foreground">{description}</span>
              )}
            </span>
          </label>
        )
      })}
    </div>
  )
}

export function Card({
  title,
  aside,
  children,
}: {
  title: string
  aside?: ReactNode
  children: ReactNode
}) {
  return (
    <section className="rounded-2xl border bg-card p-5">
      <div className="mb-4 flex items-center justify-between gap-3">
        <h2 className="text-base font-semibold">{title}</h2>
        {aside}
      </div>
      {children}
    </section>
  )
}
