import { useId, useState } from 'react'
import { useQuery } from '@tanstack/react-query'

import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { SearchBox } from '@/components/app/course/Toolbar'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { jobTitlesQuery } from '@/features/admin-users/api'
import { plain } from '@/features/authoring/departments'
import { FormField } from '@/features/auth/FormField'
import { errorMessage } from '@/lib/problem'
import { cn } from '@/lib/utils'

import { useSaveJobTitle, useSetJobTitleActive, type JobTitle } from './api'

const HEAD = 'px-3 py-2.5 text-left text-xs font-medium text-muted-foreground first:pl-5 last:pr-5'
const CELL = 'px-3 py-2.5 align-middle text-sm leading-[21px] first:pl-5 last:pr-5'
const CODE = /^[A-Za-z0-9_.-]+$/

/** SCR-A04 Chức danh (UC-22 step 1), Figma 354:20259. */
export function JobTitlesPage() {
  const query = useQuery(jobTitlesQuery)
  const [q, setQ] = useState('')
  const [active, setActive] = useState(true)
  const [editing, setEditing] = useState<string | null>(null)
  const all = query.data ?? []
  const shown = all.filter(
    (j) => j.isActive === active && (!q || plain(`${j.name} ${j.code}`).includes(plain(q))),
  )
  const current = all.find((j) => j.id === editing)

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <PageHeader
          title="Chức danh"
          description="Danh sách phẳng · dùng để lọc người dùng và tạo nhóm động"
        />
        <Button size="m" onClick={() => setEditing(null)}>
          Thêm chức danh
        </Button>
      </div>
      <div className="grid items-start gap-5 lg:grid-cols-[1fr_340px]">
        <section aria-label="Chức danh" className="overflow-hidden rounded-2xl border bg-card">
          <div className="flex flex-wrap items-center gap-3 px-5 py-4">
            <SearchBox value={q} placeholder="Tìm chức danh…" className="sm:w-[240px]" onChange={setQ} />
            <div className="ml-auto">
              <SegmentedControl
                label="Trạng thái"
                options={[true, false].map((value) => ({
                  value,
                  label: value ? 'Đang dùng' : 'Ngưng dùng',
                  content: (
                    <>
                      {value ? 'Đang dùng' : 'Ngưng dùng'}
                      <span className="text-xs font-medium text-muted-foreground">
                        {all.filter((j) => j.isActive === value).length}
                      </span>
                    </>
                  ),
                }))}
                value={active}
                onChange={setActive}
                itemClassName="gap-2 px-3 text-sm font-medium aria-pressed:font-semibold"
              />
            </div>
          </div>
          {query.isError ? (
            <div className="border-t p-5">
              <EmptyState
                title="Không tải được chức danh"
                description="Kiểm tra kết nối mạng rồi thử lại."
                action={
                  <Button size="m" onClick={() => void query.refetch()}>
                    Thử lại
                  </Button>
                }
              />
            </div>
          ) : shown.length === 0 ? (
            <p className="border-t px-5 py-10 text-center text-sm text-muted-foreground">
              {query.isPending ? 'Đang tải…' : 'Không có chức danh nào.'}
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[560px]">
                <thead className="bg-subtle">
                  <tr>
                    <th className={HEAD}>Chức danh</th>
                    <th className={cn(HEAD, 'w-[110px]')}>Mã</th>
                    <th className={cn(HEAD, 'w-[100px]')}>Người dùng</th>
                    <th className={cn(HEAD, 'w-[170px]')}>
                      <span className="sr-only">Thao tác</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((j) => (
                    <JobTitleRow
                      key={j.id}
                      jobTitle={j}
                      selected={editing === j.id}
                      onEdit={() => setEditing(j.id)}
                    />
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
        <div className="flex flex-col gap-4">
          <JobTitlePanel key={editing ?? 'new'} jobTitle={current} onDone={() => setEditing(null)} />
          <aside className="rounded-2xl bg-muted px-4 py-3 text-[13px] leading-5">
            <p className="font-semibold">Ngưng dùng chức danh</p>
            <p className="text-text-secondary">
              Chỉ ngưng dùng được chức danh không còn ai giữ: đổi chức danh của họ trước. Chức danh
              ngưng dùng không còn hiện khi thêm người dùng mới.
            </p>
          </aside>
        </div>
      </div>
    </>
  )
}

function JobTitleRow({
  jobTitle: j,
  selected,
  onEdit,
}: {
  jobTitle: JobTitle
  selected: boolean
  onEdit: () => void
}) {
  const toggle = useSetJobTitleActive(j.id)
  return (
    <tr className={cn('border-t', selected && 'bg-brand-subtle')}>
      <td className={cn(CELL, 'font-semibold')}>{j.name}</td>
      <td className={CELL}>{j.code}</td>
      <td className={CELL}>{j.userCount}</td>
      <td className={cn(CELL, 'text-right')}>
        {toggle.error ? (
          <span role="alert" className="mr-2 text-xs text-primary-700" title={errorMessage(toggle.error)}>
            Không ngưng dùng được
          </span>
        ) : null}
        <Button variant="ghost" size="xs" className="text-primary-700" onClick={onEdit}>
          Sửa
        </Button>
        <Button
          variant="ghost"
          size="xs"
          className="text-primary-700"
          disabled={toggle.isPending || (j.isActive && j.userCount > 0)}
          title={j.isActive && j.userCount > 0 ? 'Còn người dùng giữ chức danh này' : undefined}
          onClick={() => toggle.mutate(!j.isActive)}
        >
          {j.isActive ? 'Ngưng dùng' : 'Dùng lại'}
        </Button>
      </td>
    </tr>
  )
}

function JobTitlePanel({ jobTitle, onDone }: { jobTitle: JobTitle | undefined; onDone: () => void }) {
  const id = useId()
  const save = useSaveJobTitle(jobTitle?.id ?? null)
  const [name, setName] = useState(jobTitle?.name ?? '')
  const [code, setCode] = useState(jobTitle?.code ?? '')
  const [tried, setTried] = useState(false)
  const [saved, setSaved] = useState(false)
  const nameProblem = tried && !name.trim() ? 'Nhập tên chức danh.' : undefined
  const codeProblem =
    tried && !CODE.test(code.trim()) ? 'Mã gồm chữ không dấu, số, “-”, “_” hoặc “.”.' : undefined
  return (
    <aside className="rounded-2xl border bg-card p-5">
      <h2 className="mb-4 text-base font-semibold">
        {jobTitle ? `Sửa: ${jobTitle.name}` : 'Thêm chức danh'}
      </h2>
      <form
        noValidate
        className="flex flex-col gap-4"
        onSubmit={(e) => {
          e.preventDefault()
          setTried(true)
          setSaved(false)
          if (!name.trim() || !CODE.test(code.trim())) return
          save.mutate(
            { name: name.trim(), code: code.trim() },
            {
              onSuccess: () => {
                setSaved(true)
                setTried(false)
                if (!jobTitle) {
                  setName('')
                  setCode('')
                } else onDone()
              },
            },
          )
        }}
      >
        <FormField id={`${id}-name`} label="Tên chức danh" error={nameProblem}>
          <Input
            id={`${id}-name`}
            value={name}
            maxLength={200}
            aria-invalid={Boolean(nameProblem)}
            onChange={(e) => setName(e.target.value)}
          />
        </FormField>
        <FormField
          id={`${id}-code`}
          label="Mã"
          error={codeProblem}
          hint="Duy nhất, dùng khi nhập Excel"
        >
          <Input
            id={`${id}-code`}
            value={code}
            maxLength={50}
            aria-invalid={Boolean(codeProblem)}
            onChange={(e) => setCode(e.target.value.toUpperCase())}
          />
        </FormField>
        {save.error ? (
          <p role="alert" className="text-[13px] leading-5 text-primary-700">
            {errorMessage(save.error)}
          </p>
        ) : saved ? (
          <p role="status" className="text-[13px] leading-5 text-success">
            Đã lưu.
          </p>
        ) : null}
        <div className="flex gap-2">
          <Button type="submit" size="s" disabled={save.isPending}>
            {save.isPending ? 'Đang lưu…' : jobTitle ? 'Lưu' : 'Thêm'}
          </Button>
          {jobTitle ? (
            <Button type="button" variant="ghost" size="s" onClick={onDone}>
              Hủy
            </Button>
          ) : null}
        </div>
      </form>
    </aside>
  )
}
