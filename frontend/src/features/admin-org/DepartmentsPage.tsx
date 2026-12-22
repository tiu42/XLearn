import { useId, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Building2, Plus } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { FilterMenu } from '@/components/app/FilterMenu'
import { PageHeader } from '@/components/app/PageHeader'
import { Pill } from '@/components/app/course/Pill'
import { SearchBox } from '@/components/app/course/Toolbar'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { departmentsQuery } from '@/features/authoring/api'
import { departmentTree, plain } from '@/features/authoring/departments'
import { FormField } from '@/features/auth/FormField'
import { errorMessage } from '@/lib/problem'
import { cn } from '@/lib/utils'

import { useSaveDepartment, useSetDepartmentActive, type Department } from './api'

const HEAD = 'px-3 py-2.5 text-left text-xs font-medium text-muted-foreground first:pl-5 last:pr-5'
const CELL = 'px-3 py-2.5 align-middle text-sm leading-[21px] first:pl-5 last:pr-5'
const CODE = /^[A-Za-z0-9_.-]+$/

/** SCR-A04 Phòng ban (UC-22 step 1), Figma 354:19745. */
export function DepartmentsPage() {
  const query = useQuery(departmentsQuery)
  const [q, setQ] = useState('')
  const [status, setStatus] = useState<'ACTIVE' | 'INACTIVE' | undefined>('ACTIVE')
  const [selected, setSelected] = useState<string | 'new' | null>(null)
  const all = query.data ?? []
  const nodes = departmentTree(all, all.map((d) => d.id)).filter(({ department: d }) => {
    if (status === 'ACTIVE' && !d.isActive) return false
    if (status === 'INACTIVE' && d.isActive) return false
    return !q || plain(`${d.name} ${d.code}`).includes(plain(q))
  })
  const roots = all.filter((d) => !d.parentId && d.isActive).length
  const current = selected && selected !== 'new' ? all.find((d) => d.id === selected) : undefined

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <PageHeader
          title="Phòng ban"
          description={`Cây tổ chức · ${roots} khối, ${all.filter((d) => d.isActive).length} phòng ban đang dùng · dùng để lọc, chỉ định khóa và tạo nhóm động`}
        />
        <Button size="m" onClick={() => setSelected('new')}>
          <Plus aria-hidden />
          Thêm phòng ban
        </Button>
      </div>
      <div className="grid items-start gap-5 lg:grid-cols-[1fr_340px]">
        <section aria-label="Cây phòng ban" className="overflow-hidden rounded-2xl border bg-card">
          <div className="flex flex-wrap items-center gap-3 px-5 py-4">
            <SearchBox
              value={q}
              placeholder="Tìm tên hoặc mã phòng ban…"
              className="sm:w-[260px]"
              onChange={setQ}
            />
            <div className="ml-auto">
              <FilterMenu
                label="Trạng thái"
                options={[
                  { value: 'ACTIVE', label: 'Đang dùng' },
                  { value: 'INACTIVE', label: 'Ngưng dùng' },
                ]}
                value={status}
                onChange={setStatus}
              />
            </div>
          </div>
          {query.isError ? (
            <div className="border-t p-5">
              <EmptyState
                title="Không tải được phòng ban"
                description="Kiểm tra kết nối mạng rồi thử lại."
                action={
                  <Button size="m" onClick={() => void query.refetch()}>
                    Thử lại
                  </Button>
                }
              />
            </div>
          ) : nodes.length === 0 ? (
            <p className="border-t px-5 py-10 text-center text-sm text-muted-foreground">
              {query.isPending ? 'Đang tải…' : 'Không có phòng ban phù hợp.'}
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[620px]">
                <thead className="bg-subtle">
                  <tr>
                    <th className={HEAD}>Phòng ban</th>
                    <th className={cn(HEAD, 'w-[120px]')}>Mã</th>
                    <th className={cn(HEAD, 'w-[100px]')}>Người dùng</th>
                    <th className={cn(HEAD, 'w-[120px]')}>Trạng thái</th>
                  </tr>
                </thead>
                <tbody>
                  {nodes.map(({ department: d, depth }) => (
                    <tr
                      key={d.id}
                      className={cn(
                        'cursor-pointer border-t hover:bg-subtle/60',
                        selected === d.id && 'bg-brand-subtle hover:bg-brand-subtle',
                        !d.isActive && 'text-muted-foreground',
                      )}
                      onClick={() => setSelected(d.id)}
                    >
                      <td className={CELL}>
                        <button
                          type="button"
                          className="flex items-center gap-2 rounded-sm text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
                          style={{ paddingLeft: depth * 20 }}
                          onClick={(e) => {
                            e.stopPropagation()
                            setSelected(d.id)
                          }}
                        >
                          <Building2 aria-hidden className="size-4 text-muted-foreground" />
                          <span className={cn(depth === 0 && 'font-semibold')}>{d.name}</span>
                        </button>
                      </td>
                      <td className={CELL}>{d.code}</td>
                      <td className={CELL}>{d.userCount}</td>
                      <td className={CELL}>
                        {d.isActive ? (
                          <Pill tone="success">Đang dùng</Pill>
                        ) : (
                          <Pill>Ngưng dùng</Pill>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
        {selected ? (
          <DepartmentPanel
            key={selected}
            department={current}
            all={all}
            onSaved={(d) => setSelected(d.id)}
          />
        ) : (
          <aside className="rounded-2xl border bg-card p-5 text-[13px] leading-5 text-muted-foreground">
            Chọn một phòng ban để sửa tên, mã, phòng ban trực thuộc hoặc ngưng dùng.
          </aside>
        )}
      </div>
    </>
  )
}

function DepartmentPanel({
  department,
  all,
  onSaved,
}: {
  department: Department | undefined
  all: Department[]
  onSaved: (d: Department) => void
}) {
  const id = useId()
  const save = useSaveDepartment(department?.id ?? null)
  const setActive = useSetDepartmentActive(department?.id ?? '')
  const [name, setName] = useState(department?.name ?? '')
  const [code, setCode] = useState(department?.code ?? '')
  const [parentId, setParentId] = useState(department?.parentId ?? '')
  const [tried, setTried] = useState(false)
  const [saved, setSaved] = useState(false)

  const nameProblem = tried && !name.trim() ? 'Nhập tên phòng ban.' : undefined
  const codeProblem =
    tried && !CODE.test(code.trim()) ? 'Mã gồm chữ không dấu, số, “-”, “_” hoặc “.”.' : undefined
  // A department cannot go under itself or one below it.
  const below = new Set<string>()
  if (department) {
    const walk = (parent: string) =>
      all.filter((d) => d.parentId === parent).forEach((d) => (below.add(d.id), walk(d.id)))
    walk(department.id)
  }
  const parents = departmentTree(all, parentId ? [parentId] : []).filter(
    ({ department: d }) => d.id !== department?.id && !below.has(d.id),
  )
  const blocked = department && (department.userCount > 0 || all.some((d) => d.parentId === department.id && d.isActive))
  const error = save.error ?? setActive.error

  return (
    <aside className="rounded-2xl border bg-card p-5">
      <h2 className="mb-4 text-base font-semibold">{department ? department.name : 'Thêm phòng ban'}</h2>
      <form
        noValidate
        className="flex flex-col gap-4"
        onSubmit={(e) => {
          e.preventDefault()
          setTried(true)
          setSaved(false)
          if (!name.trim() || !CODE.test(code.trim())) return
          save.mutate(
            { name: name.trim(), code: code.trim(), parentId: parentId || null },
            {
              onSuccess: (d) => {
                setSaved(true)
                onSaved(d)
              },
            },
          )
        }}
      >
        <FormField id={`${id}-name`} label="Tên phòng ban" error={nameProblem}>
          <Input
            id={`${id}-name`}
            value={name}
            maxLength={200}
            aria-invalid={Boolean(nameProblem)}
            onChange={(e) => setName(e.target.value)}
          />
        </FormField>
        <div className="grid grid-cols-2 gap-3">
          <FormField id={`${id}-code`} label="Mã" error={codeProblem} hint="Dùng khi nhập Excel">
            <Input
              id={`${id}-code`}
              value={code}
              maxLength={50}
              aria-invalid={Boolean(codeProblem)}
              onChange={(e) => setCode(e.target.value.toUpperCase())}
            />
          </FormField>
          <FormField id={`${id}-parent`} label="Trực thuộc">
            <Select
              id={`${id}-parent`}
              value={parentId}
              onChange={(e) => setParentId(e.target.value)}
            >
              <option value="">— Cấp cao nhất</option>
              {parents.map(({ department: d, depth }) => (
                <option key={d.id} value={d.id} disabled={!d.isActive}>
                  {'\u00a0\u00a0'.repeat(depth) + d.name}
                </option>
              ))}
            </Select>
          </FormField>
        </div>
        {department ? (
          <dl className="flex flex-col gap-2 text-[13px] leading-5">
            <div className="flex justify-between">
              <dt className="text-muted-foreground">Người dùng</dt>
              <dd className="font-medium">{department.userCount}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-muted-foreground">Phòng ban con</dt>
              <dd className="font-medium">{department.childCount}</dd>
            </div>
          </dl>
        ) : null}
        {department?.isActive && blocked ? (
          <div className="rounded-xl bg-warning-subtle px-4 py-3 text-[13px] leading-5">
            <p className="font-semibold">Không thể ngưng dùng</p>
            <p className="text-text-secondary">
              Phòng ban còn {department.userCount} người dùng hoặc phòng ban con đang dùng. Chuyển
              họ sang phòng ban khác trước khi ngưng dùng.
            </p>
          </div>
        ) : null}
        {error ? (
          <p role="alert" className="text-[13px] leading-5 text-primary-700">
            {errorMessage(error)}
          </p>
        ) : saved ? (
          <p role="status" className="text-[13px] leading-5 text-success">
            Đã lưu.
          </p>
        ) : null}
        <div className="flex items-center justify-between gap-3">
          {department ? (
            <Button
              type="button"
              variant="ghost"
              size="s"
              disabled={setActive.isPending || (department.isActive && Boolean(blocked))}
              onClick={() => setActive.mutate(!department.isActive)}
            >
              {department.isActive ? 'Ngưng dùng' : 'Dùng lại'}
            </Button>
          ) : (
            <span />
          )}
          <Button type="submit" size="s" disabled={save.isPending}>
            {save.isPending ? 'Đang lưu…' : department ? 'Lưu' : 'Thêm'}
          </Button>
        </div>
      </form>
    </aside>
  )
}
