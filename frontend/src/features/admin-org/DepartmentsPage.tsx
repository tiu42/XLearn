import { useId, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Building2, CircleCheck, Plus } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { FramePage, ListFrame, STICKY_HEAD } from '@/components/app/FramePage'
import { PageHeader } from '@/components/app/PageHeader'
import { SavedNotice } from '@/components/app/PageTabs'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { TableSkeleton } from '@/components/app/TableSkeleton'
import { Pill } from '@/components/app/course/Pill'
import { SearchBox } from '@/components/app/course/Toolbar'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { departmentsQuery } from '@/features/authoring/api'
import { departmentTree, plain } from '@/features/authoring/departments'
import { SaveFailedToast } from '@/features/authoring/SaveFailedToast'
import { useSaveFailure } from '@/features/authoring/use-save-failure'
import { FormField } from '@/features/auth/FormField'
import { cn } from '@/lib/utils'

import { useSaveDepartment, useSetDepartmentActive, type Department } from './api'
import { OrgActions } from './OrgActions'
import { OrgDialog } from './OrgDialog'
import { matchesUse, USE_TABS, type Use } from './use-tabs'

const HEAD = 'px-3 py-2.5 text-left text-xs font-medium text-muted-foreground first:pl-5 last:pr-5'
const CELL = 'px-3 py-2.5 align-middle text-sm leading-[21px] first:pl-5 last:pr-5'
const CODE = /^[A-Za-z0-9_.-]+$/

/**
 * SCR-A04 Phòng ban (UC-22 step 1). Figma 354:19745, with the form in a dialog instead of a
 * side panel, like the lists of the teaching space (24/12/2026).
 */
export function DepartmentsPage() {
  const query = useQuery(departmentsQuery)
  const [q, setQ] = useState('')
  const [use, setUse] = useState<Use>('ACTIVE')
  const [editing, setEditing] = useState<Department | 'new' | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const { failure, clear, showError } = useSaveFailure()
  const all = query.data ?? []
  const nodes = departmentTree(all, all.map((d) => d.id)).filter(
    ({ department: d }) =>
      matchesUse(d, use) && (!q || plain(`${d.name} ${d.code}`).includes(plain(q))),
  )
  const roots = all.filter((d) => !d.parentId && d.isActive).length
  const open = (what: Department | 'new') => {
    setNotice(null)
    setEditing(what)
  }

  let results
  if (query.isError && !query.data) {
    results = (
      <div className="p-5">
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
    )
  } else if (!query.data) {
    results = <TableSkeleton label="Đang tải phòng ban" />
  } else if (nodes.length === 0) {
    results = (
      <div className="p-5">
        <EmptyState
          title={all.length ? 'Không có phòng ban phù hợp' : 'Chưa có phòng ban'}
          description={
            all.length
              ? 'Thử từ khóa hoặc trạng thái khác.'
              : 'Thêm phòng ban để lọc người dùng, chỉ định khóa và tạo nhóm động.'
          }
        />
      </div>
    )
  } else {
    results = (
      <table className="w-full min-w-[720px]">
        <thead className={STICKY_HEAD}>
          <tr>
            <th className={HEAD}>Phòng ban</th>
            <th className={cn(HEAD, 'w-[180px]')}>Mã</th>
            <th className={cn(HEAD, 'w-[130px]')}>Người dùng</th>
            <th className={cn(HEAD, 'w-[140px]')}>Trạng thái</th>
            <th className={cn(HEAD, 'w-[68px]')}>
              <span className="sr-only">Thao tác</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {nodes.map(({ department, depth }) => (
            <Row
              key={department.id}
              department={department}
              depth={depth}
              hasActiveChild={all.some((d) => d.parentId === department.id && d.isActive)}
              onEdit={() => open(department)}
              onToggled={setNotice}
              onError={showError}
            />
          ))}
        </tbody>
      </table>
    )
  }

  return (
    <FramePage className="min-h-[520px]">
      <SaveFailedToast failure={failure} title="Chưa đổi được trạng thái" onClose={clear} />
      <div className="flex flex-wrap items-start justify-between gap-x-4">
        <PageHeader
          title="Phòng ban"
          description={
            query.data
              ? `Cây tổ chức · ${roots} khối, ${all.filter((d) => d.isActive).length} phòng ban đang dùng`
              : 'Cây tổ chức'
          }
        />
        <div className="flex items-start gap-4">
          <SavedNotice icon={<CircleCheck aria-hidden className="size-4" />}>{notice}</SavedNotice>
          <Button size="m" className="mb-6" onClick={() => open('new')}>
            <Plus aria-hidden />
            Thêm phòng ban
          </Button>
        </div>
      </div>
      <ListFrame
        label="Cây phòng ban"
        scrollKey={`${use}:${q}`}
        toolbar={
          <>
            <SearchBox value={q} placeholder="Tìm tên hoặc mã phòng ban…" onChange={setQ} />
            <SegmentedControl
              label="Trạng thái phòng ban"
              options={USE_TABS.map((tab) => ({
                value: tab.value,
                label: tab.label,
                content: (
                  <>
                    {tab.label}
                    <span className="text-xs font-medium text-muted-foreground">
                      {query.data?.filter((d) => matchesUse(d, tab.value)).length}
                    </span>
                  </>
                ),
              }))}
              value={use}
              onChange={setUse}
              itemClassName="gap-2 px-3 text-sm font-medium aria-pressed:font-semibold"
            />
          </>
        }
      >
        {results}
      </ListFrame>
      {editing ? (
        <DepartmentDialog
          department={editing === 'new' ? undefined : editing}
          all={all}
          onClose={() => setEditing(null)}
          onSaved={(d) => {
            setNotice(editing === 'new' ? `Đã thêm ${d.name}.` : 'Đã lưu thay đổi.')
            setEditing(null)
          }}
        />
      ) : null}
    </FramePage>
  )
}

function Row({
  department: d,
  depth,
  hasActiveChild,
  onEdit,
  onToggled,
  onError,
}: {
  department: Department
  depth: number
  hasActiveChild: boolean
  onEdit: () => void
  onToggled: (notice: string) => void
  onError: (error: Error) => void
}) {
  const toggle = useSetDepartmentActive(d.id)
  return (
    <tr
      className={cn(
        'relative border-t transition-colors hover:bg-muted/50',
        !d.isActive && 'text-muted-foreground',
      )}
    >
      <td className={CELL}>
        {/* Covers the row, so the whole row opens the form with one button to tab to. */}
        <button
          type="button"
          className="flex scroll-mt-14 items-center gap-2 text-left outline-none after:absolute after:inset-0 focus-visible:after:ring-3 focus-visible:after:ring-ring/50 focus-visible:after:ring-inset"
          style={{ paddingLeft: depth * 20 }}
          onClick={onEdit}
        >
          <Building2 aria-hidden className="size-4 shrink-0 text-muted-foreground" />
          <span className={cn('wrap-anywhere', depth === 0 && 'font-semibold')}>{d.name}</span>
        </button>
      </td>
      <td className={cn(CELL, 'wrap-anywhere')}>{d.code}</td>
      <td className={CELL}>{d.userCount}</td>
      <td className={CELL}>
        {d.isActive ? <Pill tone="success">Đang dùng</Pill> : <Pill>Ngưng dùng</Pill>}
      </td>
      <td className={cn(CELL, 'text-right')}>
        <OrgActions
          name={d.name}
          isActive={d.isActive}
          kept={
            d.userCount > 0 ? 'còn người dùng' : hasActiveChild ? 'còn phòng ban con' : undefined
          }
          busy={toggle.isPending}
          onEdit={onEdit}
          onToggle={() =>
            toggle.mutate(!d.isActive, {
              onSuccess: () =>
                onToggled(d.isActive ? `Đã ngưng dùng ${d.name}.` : `Đã dùng lại ${d.name}.`),
              onError,
            })
          }
        />
      </td>
    </tr>
  )
}

function DepartmentDialog({
  department,
  all,
  onClose,
  onSaved,
}: {
  department: Department | undefined
  all: Department[]
  onClose: () => void
  onSaved: (d: Department) => void
}) {
  const id = useId()
  const save = useSaveDepartment(department?.id ?? null)
  const [name, setName] = useState(department?.name ?? '')
  const [code, setCode] = useState(department?.code ?? '')
  const [parentId, setParentId] = useState(department?.parentId ?? '')
  const [tried, setTried] = useState(false)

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

  return (
    <OrgDialog
      title={department ? 'Sửa phòng ban' : 'Thêm phòng ban'}
      submitLabel={department ? 'Lưu' : 'Thêm'}
      error={save.error}
      busy={save.isPending}
      onClose={onClose}
      onSubmit={() => {
        setTried(true)
        if (!name.trim() || !CODE.test(code.trim())) return
        save.mutate(
          { name: name.trim(), code: code.trim(), parentId: parentId || null },
          { onSuccess: onSaved },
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
    </OrgDialog>
  )
}
