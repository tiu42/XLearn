import { useId, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { CircleCheck, Plus } from 'lucide-react'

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
import { jobTitlesQuery } from '@/features/admin-users/api'
import { plain } from '@/features/authoring/departments'
import { SaveFailedToast } from '@/features/authoring/SaveFailedToast'
import { useSaveFailure } from '@/features/authoring/use-save-failure'
import { FormField } from '@/features/auth/FormField'
import { cn } from '@/lib/utils'

import { useSaveJobTitle, useSetJobTitleActive, type JobTitle } from './api'
import { OrgActions } from './OrgActions'
import { OrgDialog } from './OrgDialog'
import { matchesUse, USE_TABS, type Use } from './use-tabs'

const HEAD = 'px-3 py-2.5 text-left text-xs font-medium text-muted-foreground first:pl-5 last:pr-5'
const CELL = 'px-3 py-2.5 align-middle text-sm leading-[21px] first:pl-5 last:pr-5'
const CODE = /^[A-Za-z0-9_.-]+$/

/**
 * SCR-A04 Chức danh (UC-22 step 1). Figma 354:20259, with the form in a dialog instead of a
 * side panel, like the lists of the teaching space (24/12/2026).
 */
export function JobTitlesPage() {
  const query = useQuery(jobTitlesQuery)
  const [q, setQ] = useState('')
  const [use, setUse] = useState<Use>('ACTIVE')
  const [editing, setEditing] = useState<JobTitle | 'new' | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const { failure, clear, showError } = useSaveFailure()
  const all = query.data ?? []
  const shown = all.filter(
    (j) => matchesUse(j, use) && (!q || plain(`${j.name} ${j.code}`).includes(plain(q))),
  )
  const open = (what: JobTitle | 'new') => {
    setNotice(null)
    setEditing(what)
  }

  let results
  if (query.isError && !query.data) {
    results = (
      <div className="p-5">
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
    )
  } else if (!query.data) {
    results = <TableSkeleton label="Đang tải chức danh" />
  } else if (shown.length === 0) {
    results = (
      <div className="p-5">
        <EmptyState
          title={all.length ? 'Không có chức danh phù hợp' : 'Chưa có chức danh'}
          description={
            all.length
              ? 'Thử từ khóa hoặc trạng thái khác.'
              : 'Thêm chức danh để lọc người dùng và tạo nhóm động.'
          }
        />
      </div>
    )
  } else {
    results = (
      <table className="w-full min-w-[720px]">
        <thead className={STICKY_HEAD}>
          <tr>
            <th className={HEAD}>Chức danh</th>
            <th className={cn(HEAD, 'w-[180px]')}>Mã</th>
            <th className={cn(HEAD, 'w-[130px]')}>Người dùng</th>
            <th className={cn(HEAD, 'w-[140px]')}>Trạng thái</th>
            <th className={cn(HEAD, 'w-[68px]')}>
              <span className="sr-only">Thao tác</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {shown.map((j) => (
            <Row
              key={j.id}
              jobTitle={j}
              onEdit={() => open(j)}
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
          title="Chức danh"
          description="Dùng để lọc người dùng và tạo nhóm động. Chức danh ngưng dùng không còn hiện khi thêm người dùng."
        />
        <div className="flex items-start gap-4">
          <SavedNotice icon={<CircleCheck aria-hidden className="size-4" />}>{notice}</SavedNotice>
          <Button size="m" className="mb-6" onClick={() => open('new')}>
            <Plus aria-hidden />
            Thêm chức danh
          </Button>
        </div>
      </div>
      <ListFrame
        label="Danh sách chức danh"
        scrollKey={`${use}:${q}`}
        toolbar={
          <>
            <SearchBox value={q} placeholder="Tìm tên hoặc mã chức danh…" onChange={setQ} />
            <SegmentedControl
              label="Trạng thái chức danh"
              options={USE_TABS.map((tab) => ({
                value: tab.value,
                label: tab.label,
                content: (
                  <>
                    {tab.label}
                    <span className="text-xs font-medium text-muted-foreground">
                      {query.data?.filter((j) => matchesUse(j, tab.value)).length}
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
        <JobTitleDialog
          jobTitle={editing === 'new' ? undefined : editing}
          onClose={() => setEditing(null)}
          onSaved={(j) => {
            setNotice(editing === 'new' ? `Đã thêm ${j.name}.` : 'Đã lưu thay đổi.')
            setEditing(null)
          }}
        />
      ) : null}
    </FramePage>
  )
}

function Row({
  jobTitle: j,
  onEdit,
  onToggled,
  onError,
}: {
  jobTitle: JobTitle
  onEdit: () => void
  onToggled: (notice: string) => void
  onError: (error: Error) => void
}) {
  const toggle = useSetJobTitleActive(j.id)
  return (
    <tr
      className={cn(
        'relative border-t transition-colors hover:bg-muted/50',
        !j.isActive && 'text-muted-foreground',
      )}
    >
      <td className={CELL}>
        {/* Covers the row, so the whole row opens the form with one button to tab to. */}
        <button
          type="button"
          className="scroll-mt-14 text-left font-semibold wrap-anywhere outline-none after:absolute after:inset-0 focus-visible:after:ring-3 focus-visible:after:ring-ring/50 focus-visible:after:ring-inset"
          onClick={onEdit}
        >
          {j.name}
        </button>
      </td>
      <td className={cn(CELL, 'wrap-anywhere')}>{j.code}</td>
      <td className={CELL}>{j.userCount}</td>
      <td className={CELL}>
        {j.isActive ? <Pill tone="success">Đang dùng</Pill> : <Pill>Ngưng dùng</Pill>}
      </td>
      <td className={cn(CELL, 'text-right')}>
        <OrgActions
          name={j.name}
          isActive={j.isActive}
          kept={j.userCount > 0 ? 'còn người giữ' : undefined}
          busy={toggle.isPending}
          onEdit={onEdit}
          onToggle={() =>
            toggle.mutate(!j.isActive, {
              onSuccess: () =>
                onToggled(j.isActive ? `Đã ngưng dùng ${j.name}.` : `Đã dùng lại ${j.name}.`),
              onError,
            })
          }
        />
      </td>
    </tr>
  )
}

function JobTitleDialog({
  jobTitle,
  onClose,
  onSaved,
}: {
  jobTitle: JobTitle | undefined
  onClose: () => void
  onSaved: (j: JobTitle) => void
}) {
  const id = useId()
  const save = useSaveJobTitle(jobTitle?.id ?? null)
  const [name, setName] = useState(jobTitle?.name ?? '')
  const [code, setCode] = useState(jobTitle?.code ?? '')
  const [tried, setTried] = useState(false)
  const nameProblem = tried && !name.trim() ? 'Nhập tên chức danh.' : undefined
  const codeProblem =
    tried && !CODE.test(code.trim()) ? 'Mã gồm chữ không dấu, số, “-”, “_” hoặc “.”.' : undefined
  return (
    <OrgDialog
      title={jobTitle ? 'Sửa chức danh' : 'Thêm chức danh'}
      submitLabel={jobTitle ? 'Lưu' : 'Thêm'}
      error={save.error}
      busy={save.isPending}
      onClose={onClose}
      onSubmit={() => {
        setTried(true)
        if (!name.trim() || !CODE.test(code.trim())) return
        save.mutate({ name: name.trim(), code: code.trim() }, { onSuccess: onSaved })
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
    </OrgDialog>
  )
}
