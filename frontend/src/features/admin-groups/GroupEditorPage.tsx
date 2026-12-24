import { useId, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import { CircleAlert, CircleCheck, FileSpreadsheet, Trash2 } from 'lucide-react'

import { Breadcrumb } from '@/components/app/Breadcrumb'
import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { SavedNotice } from '@/components/app/PageTabs'
import { Pagination } from '@/components/app/Pagination'
import { Person } from '@/components/app/Person'
import { ScrollArea } from '@/components/app/ScrollArea'
import { TableSkeleton } from '@/components/app/TableSkeleton'
import { SearchBox } from '@/components/app/course/Toolbar'
import { Alert, AlertDescription } from '@/components/ui/alert'
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { jobTitlesQuery, usersQuery } from '@/features/admin-users/api'
import { Card } from '@/features/admin-users/UserFields'
import { DepartmentPicker } from '@/features/authoring/DepartmentPicker'
import { SaveFailedToast } from '@/features/authoring/SaveFailedToast'
import { useSaveFailure } from '@/features/authoring/use-save-failure'
import { FormField } from '@/features/auth/FormField'
import { PeopleFileError, readPeopleFile } from '@/features/learners/read-people-file'
import { ApiError, errorMessage } from '@/lib/problem'
import { useCursorPager } from '@/lib/use-cursor-pager'
import { cn } from '@/lib/utils'

import {
  groupQuery,
  MEMBERS_PAGE_SIZE,
  membersQuery,
  useChangeMembers,
  useCreateGroup,
  useDeleteGroup,
  useUpdateGroup,
  type GroupCriteria,
  type GroupMembersResult,
  type UserGroupDetail,
  type UserGroupType,
} from './api'

const HEAD = 'px-3 py-2.5 text-left text-xs font-medium text-muted-foreground first:pl-5 last:pr-5'
const CELL = 'px-3 py-3 align-middle text-sm leading-[21px] first:pl-5 last:pr-5'

/** SCR-A14 Chi tiết nhóm (UC-22 step 5), Figma 354:21107 / 354:21451. */
export function GroupPage({ groupId }: { groupId: string }) {
  const query = useQuery(groupQuery(groupId))
  if (query.data) return <GroupEditor key={query.data.id} group={query.data} />
  if (!query.isError) return <p className="py-10 text-center text-sm text-muted-foreground">Đang tải…</p>
  const missing = query.error instanceof ApiError && [400, 404].includes(query.error.status)
  return (
    <EmptyState
      title={missing ? 'Không tìm thấy nhóm' : 'Không tải được nhóm'}
      description={missing ? 'Nhóm không tồn tại hoặc đã bị xóa.' : 'Kiểm tra kết nối mạng rồi thử lại.'}
      action={
        <Button asChild size="m">
          <Link to="/admin/groups">Nhóm người dùng</Link>
        </Button>
      }
    />
  )
}

export function NewGroupPage() {
  return <GroupEditor group={undefined} />
}

/** The frame of a list of choices. */
const PICKER = 'max-h-64 overflow-hidden rounded-xl border'

const EMPTY_CRITERIA: GroupCriteria = {
  departmentIds: [],
  includeSubDepartments: true,
  jobTitleIds: [],
}

function GroupEditor({ group }: { group: UserGroupDetail | undefined }) {
  const id = useId()
  const navigate = useNavigate()
  const create = useCreateGroup()
  const update = useUpdateGroup(group?.id ?? '')
  const jobTitles = useQuery(jobTitlesQuery)
  const [name, setName] = useState(group?.name ?? '')
  const [description, setDescription] = useState(group?.description ?? '')
  const [type, setType] = useState<UserGroupType>(group?.type ?? 'STATIC')
  const [criteria, setCriteria] = useState<GroupCriteria>(group?.criteria ?? EMPTY_CRITERIA)
  const [tried, setTried] = useState(false)
  const [saved, setSaved] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const { failure, clear, showError } = useSaveFailure()
  const save = group ? update : create

  const nameProblem = tried && !name.trim() ? 'Nhập tên nhóm.' : undefined
  const noCriteria =
    type === 'DYNAMIC' && !criteria.departmentIds?.length && !criteria.jobTitleIds?.length
  const criteriaProblem = tried && noCriteria ? 'Chọn ít nhất một phòng ban hoặc chức danh.' : undefined
  const inUse = group ? group.usage.courses + group.usage.exams > 0 : false

  const submit = () => {
    setTried(true)
    setSaved(false)
    clear()
    if (!name.trim() || noCriteria) return
    const body = {
      name: name.trim(),
      description: description.trim() || null,
      ...(type === 'DYNAMIC' ? { criteria } : {}),
    }
    if (group) {
      update.mutate(body, {
        onSuccess: () => {
          setSaved(true)
          setTried(false)
        },
        onError: (error) => showError(error),
      })
    } else {
      create.mutate(
        { ...body, type },
        {
          onSuccess: (g) =>
            void navigate({ to: '/admin/groups/$groupId', params: { groupId: g.id } }),
          onError: (error) => showError(error),
        },
      )
    }
  }

  return (
    <>
      <form
        noValidate
        onSubmit={(e) => {
          e.preventDefault()
          submit()
        }}
      >
        <SaveFailedToast
          failure={failure}
          title={group ? 'Chưa lưu được nhóm' : 'Chưa tạo được nhóm'}
          onClose={clear}
        />
        <Breadcrumb
          parent={<Link to="/admin/groups">Nhóm người dùng</Link>}
          current={group?.name ?? 'Tạo nhóm'}
        />
        <div className="flex flex-wrap items-start justify-between gap-x-4">
          <PageHeader
            title={group?.name ?? 'Tạo nhóm'}
            description={
              group
                ? `${group.type === 'STATIC' ? 'Nhóm tĩnh' : 'Nhóm động'} · ${group.memberCount} thành viên${
                    group.type === 'DYNAMIC' ? ' (tạm tính) · cập nhật tự động khi người dùng đổi phòng ban hoặc chức danh' : ''
                  }`
                : 'Nhóm tĩnh: thêm từng người hoặc nhập Excel. Nhóm động: thành viên tự tính theo tiêu chí.'
            }
          />
          <div className="flex flex-wrap items-start justify-end gap-x-4">
            <SavedNotice icon={<CircleCheck aria-hidden className="size-4" />}>
              {saved ? 'Đã lưu thay đổi.' : null}
            </SavedNotice>
            <div className="mb-6 flex gap-3">
              {group ? (
                <Button
                  type="button"
                  variant="outline"
                  size="m"
                  className="border-input bg-surface"
                  disabled={inUse}
                  title={inUse ? 'Nhóm đang được dùng' : undefined}
                  onClick={() => setDeleting(true)}
                >
                  <Trash2 aria-hidden />
                  Xóa nhóm
                </Button>
              ) : (
                <Button asChild variant="outline" size="m" className="border-input bg-surface">
                  <Link to="/admin/groups">Hủy</Link>
                </Button>
              )}
              <Button type="submit" size="m" disabled={save.isPending}>
                {save.isPending ? 'Đang lưu…' : group ? 'Lưu thay đổi' : 'Tạo nhóm'}
              </Button>
            </div>
          </div>
        </div>
        {group?.usedBy.length ? (
          <Alert
            role="note"
            variant="warning"
            className="mb-5"
            dismissKey={`group-in-use:${group.id}`}
          >
            <CircleAlert />
            <AlertDescription className="text-[13px] leading-5">
              Chưa thể xóa nhóm: đang được dùng ở {group.usage.courses} khóa và {group.usage.exams}{' '}
              kỳ thi. Gỡ nhóm khỏi các nơi này trước.
            </AlertDescription>
          </Alert>
        ) : null}
        <div className="grid items-start gap-5 lg:grid-cols-[1fr_320px]">
          <div className="flex flex-col gap-5">
            <Card title="Thiết lập nhóm">
              <div className="flex flex-col gap-4">
                <FormField id={`${id}-name`} label="Tên nhóm" error={nameProblem}>
                  <Input
                    id={`${id}-name`}
                    value={name}
                    maxLength={200}
                    aria-invalid={Boolean(nameProblem)}
                    onChange={(e) => setName(e.target.value)}
                  />
                </FormField>
                <FormField id={`${id}-description`} label="Mô tả">
                  <Textarea
                    id={`${id}-description`}
                    value={description}
                    maxLength={500}
                    rows={2}
                    onChange={(e) => setDescription(e.target.value)}
                  />
                </FormField>
                <fieldset className="grid gap-3 sm:grid-cols-2" disabled={Boolean(group)}>
                  <legend className="sr-only">Loại nhóm</legend>
                  {(['STATIC', 'DYNAMIC'] as const).map((t) => (
                    <label
                      key={t}
                      className={cn(
                        'flex cursor-pointer items-start gap-3 rounded-xl border px-4 py-3 text-sm has-disabled:cursor-default',
                        type === t && 'border-brand-border bg-brand-subtle',
                      )}
                    >
                      <input
                        type="radio"
                        name={`${id}-type`}
                        className="mt-1 accent-primary"
                        checked={type === t}
                        onChange={() => setType(t)}
                      />
                      <span>
                        <span className="block font-semibold">
                          {t === 'STATIC' ? 'Nhóm tĩnh' : 'Nhóm động'}
                        </span>
                        <span className="text-[13px] leading-5 text-muted-foreground">
                          {t === 'STATIC'
                            ? 'Thêm thành viên bằng tìm kiếm hoặc nhập Excel'
                            : 'Thành viên tự tính theo tiêu chí'}
                        </span>
                      </span>
                    </label>
                  ))}
                </fieldset>
              </div>
            </Card>
            {type === 'DYNAMIC' ? (
              <Card title="Tiêu chí (thỏa mãn tất cả)">
                <div className="grid gap-5 md:grid-cols-2">
                  <div className="flex flex-col gap-2">
                    <span className="text-sm font-semibold">Phòng ban</span>
                    <ScrollArea className={PICKER}>
                      <DepartmentPicker
                        label="Phòng ban của nhóm động"
                        value={criteria.departmentIds ?? []}
                        includeSub={criteria.includeSubDepartments !== false}
                        onChange={(departmentIds) => setCriteria((c) => ({ ...c, departmentIds }))}
                        // The frame around it scrolls.
                        className="max-h-none overflow-visible rounded-none border-0"
                      />
                    </ScrollArea>
                    <label className="flex items-center gap-2 text-[13px]">
                      <Checkbox
                        checked={criteria.includeSubDepartments !== false}
                        onCheckedChange={(on) =>
                          setCriteria((c) => ({ ...c, includeSubDepartments: on === true }))
                        }
                      />
                      Gồm cả phòng ban con
                    </label>
                  </div>
                  <div className="flex flex-col gap-2">
                    <span className="text-sm font-semibold">Chức danh</span>
                    <ScrollArea className={PICKER} contentClassName="p-1.5">
                      {(jobTitles.data ?? [])
                        .filter((j) => j.isActive || criteria.jobTitleIds?.includes(j.id))
                        .map((j) => (
                          <label
                            key={j.id}
                            className="flex items-center gap-2.5 rounded-md px-2 py-1.5 text-sm hover:bg-muted"
                          >
                            <Checkbox
                              checked={criteria.jobTitleIds?.includes(j.id) ?? false}
                              onCheckedChange={(on) =>
                                setCriteria((c) => ({
                                  ...c,
                                  jobTitleIds: on
                                    ? [...(c.jobTitleIds ?? []), j.id]
                                    : (c.jobTitleIds ?? []).filter((x) => x !== j.id),
                                }))
                              }
                            />
                            {j.name}
                          </label>
                        ))}
                    </ScrollArea>
                    <p className="text-[13px] leading-5 text-muted-foreground">
                      Không chọn chức danh nào: mọi chức danh.
                    </p>
                  </div>
                </div>
                {criteriaProblem ? (
                  <p className="mt-3 text-[13px] text-destructive">{criteriaProblem}</p>
                ) : null}
              </Card>
            ) : null}
          </div>
          {group ? <Usage group={group} /> : null}
        </div>
      </form>
      {group ? <Members group={group} /> : null}
      {group ? <DeleteDialog group={group} open={deleting} onOpenChange={setDeleting} /> : null}
    </>
  )
}

function DeleteDialog({
  group,
  open,
  onOpenChange,
}: {
  group: UserGroupDetail
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const navigate = useNavigate()
  const remove = useDeleteGroup(group.id)
  return (
    <AlertDialog
      open={open}
      onOpenChange={(next) => {
        if (remove.isPending) return
        remove.reset()
        onOpenChange(next)
      }}
    >
      <AlertDialogContent>
        <AlertDialogTitle>Xóa nhóm?</AlertDialogTitle>
        <AlertDialogDescription>
          <span className="mb-1 block font-semibold break-words text-foreground">{group.name}</span>
          Nhóm sẽ biến mất khỏi danh sách và không khôi phục được từ giao diện. Tài khoản của các
          thành viên không bị ảnh hưởng.
        </AlertDialogDescription>
        {remove.isError ? (
          <p role="alert" className="text-[13px] leading-5 text-primary-700">
            {errorMessage(remove.error)}
          </p>
        ) : null}
        <AlertDialogFooter>
          <AlertDialogCancel asChild>
            <Button
              variant="outline"
              size="m"
              className="border-input bg-surface"
              disabled={remove.isPending}
            >
              Hủy
            </Button>
          </AlertDialogCancel>
          <Button
            size="m"
            disabled={remove.isPending}
            onClick={() =>
              remove.mutate(undefined, {
                onSuccess: () => void navigate({ to: '/admin/groups' }),
              })
            }
          >
            {remove.isPending ? 'Đang xóa…' : 'Xóa nhóm'}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}

function Usage({ group }: { group: UserGroupDetail }) {
  return (
    <Card title="Đang dùng ở">
      {group.usedBy.length ? (
        <ul className="flex flex-col gap-3 text-sm">
          {group.usedBy.map((u) => (
            <li key={`${u.kind}-${u.id}`}>
              <span className="font-semibold">{u.kind === 'COURSE' ? 'Khóa: ' : 'Kỳ thi: '}</span>
              {u.title}
              <span className="block text-[13px] text-muted-foreground">
                {u.kind === 'COURSE' ? 'Chỉ định người học' : 'Gán thí sinh'}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-[13px] text-muted-foreground">Chưa dùng ở khóa học hay kỳ thi nào.</p>
      )}
    </Card>
  )
}

function Members({ group }: { group: UserGroupDetail }) {
  const [q, setQ] = useState('')
  const pager = useCursorPager(q)
  const members = useQuery(membersQuery(group.id, q.trim() || undefined, pager.cursor))
  const change = useChangeMembers(group.id)
  const editable = group.type === 'STATIC'
  const items = members.data?.items
  const nextCursor = members.data?.page.nextCursor

  let results
  if (members.isError && !items) {
    results = (
      <div className="border-t p-5">
        <EmptyState
          title="Không tải được thành viên"
          description="Kiểm tra kết nối mạng rồi thử lại."
          action={
            <Button size="m" onClick={() => void members.refetch()}>
              Thử lại
            </Button>
          }
        />
      </div>
    )
  } else if (!items) {
    results = (
      <div className="border-t">
        <TableSkeleton label="Đang tải thành viên" />
      </div>
    )
  } else if (items.length === 0 && pager.page === 1) {
    results = (
      <div className="border-t p-5">
        <EmptyState
          title={q ? 'Không có thành viên phù hợp' : 'Nhóm chưa có thành viên'}
          description={
            q
              ? 'Thử từ khóa khác.'
              : editable
                ? 'Tìm từng người hoặc nhập danh sách email từ Excel.'
                : 'Chưa có ai thỏa tiêu chí đã lưu.'
          }
        />
      </div>
    )
  } else {
    results = (
      <>
        <div className="overflow-x-auto border-t">
          <table
            aria-busy={members.isPlaceholderData}
            className={cn(
              'w-full min-w-[720px]',
              members.isPlaceholderData && 'opacity-60 transition-opacity',
            )}
          >
            <thead className="bg-subtle">
              <tr>
                <th className={HEAD}>Thành viên</th>
                <th className={cn(HEAD, 'w-[220px]')}>Phòng ban</th>
                <th className={cn(HEAD, 'w-[200px]')}>Chức danh</th>
                {editable ? (
                  <th className={cn(HEAD, 'w-[96px]')}>
                    <span className="sr-only">Thao tác</span>
                  </th>
                ) : null}
              </tr>
            </thead>
            <tbody>
              {items.map((m) => (
                <tr key={m.id} className="border-t transition-colors hover:bg-muted/50">
                  <td className={cn(CELL, 'max-w-0')}>
                    <Person name={m.fullName}>{m.email}</Person>
                  </td>
                  <td className={CELL}>{m.departmentName ?? '—'}</td>
                  <td className={CELL}>{m.jobTitleName ?? '—'}</td>
                  {editable ? (
                    <td className={cn(CELL, 'text-right')}>
                      <Button
                        variant="outline"
                        size="s"
                        className="border-input bg-surface"
                        aria-label={`Gỡ ${m.fullName} khỏi nhóm`}
                        disabled={change.isPending}
                        onClick={() => change.mutate({ remove: [m.id] })}
                      >
                        Gỡ
                      </Button>
                    </td>
                  ) : null}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="border-t px-5 pb-4 [&>nav]:mt-0 [&>nav]:border-t-0">
          <Pagination
            page={pager.page}
            pageSize={MEMBERS_PAGE_SIZE}
            shown={items.length}
            totalCount={members.data?.totalCount ?? 0}
            unit="thành viên"
            busy={members.isPlaceholderData}
            onPrevious={pager.page > 1 ? pager.previous : undefined}
            onNext={nextCursor ? () => pager.next(nextCursor) : undefined}
          />
        </div>
      </>
    )
  }

  return (
    <section aria-label="Thành viên" className="mt-5 rounded-2xl border bg-card">
      <div className="flex flex-wrap items-center gap-3 px-5 py-4">
        <div className="mr-auto">
          <h2 className="text-base font-semibold">
            {editable ? 'Thành viên' : 'Thành viên tạm tính'} ·{' '}
            {members.data?.totalCount ?? group.memberCount}
          </h2>
          {editable ? null : (
            <p className="text-[13px] leading-5 text-muted-foreground">
              Tính theo tiêu chí đã lưu. Khi nhóm dùng để gán thí sinh, người mới thỏa tiêu chí
              cũng thành thí sinh.
            </p>
          )}
        </div>
        <SearchBox value={q} placeholder="Tìm trong nhóm…" onChange={setQ} />
      </div>
      {editable ? <AddPeople groupId={group.id} /> : null}
      {results}
    </section>
  )
}

/** Search to add one person, or an Excel list of emails (5b). Figma 354:21451. */
function AddPeople({ groupId }: { groupId: string }) {
  const input = useRef<HTMLInputElement>(null)
  const [q, setQ] = useState('')
  const [fileName, setFileName] = useState<string | null>(null)
  const [fileError, setFileError] = useState<string | null>(null)
  const [result, setResult] = useState<GroupMembersResult | null>(null)
  const change = useChangeMembers(groupId)
  const term = q.trim()
  const found = useQuery({
    ...usersQuery({ q: term, status: 'ACTIVE', limit: 8 }),
    enabled: term.length >= 2,
  })
  const add = (identifiers: string[], file: string | null) =>
    change.mutate(
      { add: identifiers },
      {
        onSuccess: (r) => {
          setResult(r)
          setFileName(file)
          setQ('')
        },
      },
    )
  return (
    <div className="border-t px-5 py-4">
      <div className="flex flex-wrap gap-3">
        <div className="relative min-w-60 flex-1">
          <Input
            value={q}
            placeholder="Thêm người dùng: nhập tên hoặc email…"
            aria-label="Thêm người dùng"
            onChange={(e) => setQ(e.target.value)}
          />
          {term.length >= 2 && found.data ? (
            <ScrollArea className="absolute z-10 mt-1 max-h-72 w-full overflow-hidden rounded-xl border bg-popover shadow-md">
              <ul>
                {found.data.items.length === 0 ? (
                  <li className="px-3 py-2 text-sm text-muted-foreground">Không tìm thấy ai.</li>
                ) : (
                  found.data.items.map((u) => (
                    <li key={u.id}>
                      <button
                        type="button"
                        className="flex w-full items-center gap-2 px-3 py-2 text-left outline-none hover:bg-muted focus-visible:bg-muted"
                        onClick={() => add([u.id], null)}
                      >
                        <Person name={u.fullName}>{u.email}</Person>
                      </button>
                    </li>
                  ))
                )}
              </ul>
            </ScrollArea>
          ) : null}
        </div>
        <input
          ref={input}
          type="file"
          accept=".xlsx"
          className="sr-only"
          tabIndex={-1}
          onChange={async (e) => {
            const file = e.target.files?.[0]
            e.target.value = ''
            if (!file) return
            setFileError(null)
            try {
              add(await readPeopleFile(file), file.name)
            } catch (error) {
              setFileError(error instanceof PeopleFileError ? error.message : errorMessage(error))
            }
          }}
        />
        <Button
          type="button"
          variant="outline"
          size="m"
          className="border-input bg-surface"
          disabled={change.isPending}
          onClick={() => input.current?.click()}
        >
          <FileSpreadsheet aria-hidden />
          Nhập từ Excel
        </Button>
      </div>
      <p className="mt-2 text-[13px] text-muted-foreground">
        Tệp Excel cần một cột “Email”, mỗi dòng một người.
      </p>
      {fileError || change.error ? (
        <p role="alert" className="mt-2 text-[13px] text-primary-700">
          {fileError ?? errorMessage(change.error)}
        </p>
      ) : null}
      {result ? (
        <div role="status" className="mt-3 rounded-xl bg-subtle px-4 py-3 text-[13px] leading-5">
          {fileName ? <p className="font-semibold">Kết quả nhập {fileName}</p> : null}
          <p>
            Đã thêm {result.added}
            {result.alreadyIn ? ` · ${result.alreadyIn} đã có trong nhóm` : ''}
            {result.notFound.length ? ` · ${result.notFound.length} không tìm thấy` : ''}
          </p>
          {result.notFound.length ? (
            <p className="text-primary-700">Không tìm thấy: {result.notFound.slice(0, 20).join(', ')}</p>
          ) : null}
        </div>
      ) : null}
    </div>
  )
}
