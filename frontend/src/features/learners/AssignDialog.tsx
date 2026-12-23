import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { FileSpreadsheet, X } from 'lucide-react'

import { Person } from '@/components/app/Person'
import { GroupPicker } from '@/features/admin-groups/GroupPicker'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { vnDay } from '@/components/app/course/format'
import { SearchBox } from '@/components/app/course/Toolbar'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Dialog,
  DialogBody,
  DialogClose,
  DialogContent,
  DialogFooter,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { FormField } from '@/features/auth/FormField'
import { departmentsQuery } from '@/features/authoring/api'
import { DepartmentPicker } from '@/features/authoring/DepartmentPicker'
import { errorMessage } from '@/lib/problem'
import { cn } from '@/lib/utils'

import {
  ASSIGNABLE_LIMIT,
  assignableUsersQuery,
  assignmentPreviewQuery,
  useAssignLearners,
  type AssignableUser,
  type AssignInput,
  type AssignResult,
} from './api'
import { PeopleFileError, readPeopleFile } from './read-people-file'

type Tab = 'users' | 'departments' | 'groups' | 'file'
type PeopleFile = { name: string; people: string[] }

const PREVIEW_DELAY_MS = 300
const MAX_DEPARTMENTS = 50

/** The value once it has stayed the same for a moment. */
function useSettled<T>(value: T, key: string): { value: T; settled: boolean } {
  const [last, setLast] = useState({ value, key })
  useEffect(() => {
    if (last.key === key) return
    const timer = window.setTimeout(() => setLast({ value, key }), PREVIEW_DELAY_MS)
    return () => window.clearTimeout(timer)
  }, [value, key, last.key])
  return { value: last.value, settled: last.key === key }
}

/**
 * UC-15 step 7 (Figma 339:16339, 339:16796, 339:17232): people, departments and an Excel list
 * add up to one assignment. Mounted only while open.
 */
export function AssignDialog({ courseId, onClose }: { courseId: string; onClose: () => void }) {
  const uid = useId()
  const [tab, setTab] = useState<Tab>('users')
  const [users, setUsers] = useState<AssignableUser[]>([])
  const [departmentIds, setDepartmentIds] = useState<string[]>([])
  const [includeSub, setIncludeSub] = useState(true)
  const [groupIds, setGroupIds] = useState<string[]>([])
  const [file, setFile] = useState<PeopleFile | null>(null)
  const [dueDate, setDueDate] = useState('')
  const assign = useAssignLearners(courseId)

  const people: AssignInput = {
    userIds: users.map((u) => u.id),
    departmentIds,
    includeSubDepartments: includeSub,
    groupIds,
    identifiers: file?.people ?? [],
  }
  const chosen =
    users.length + departmentIds.length + groupIds.length + (file?.people.length ?? 0) > 0
  const { value: asked, settled } = useSettled(people, JSON.stringify(people))
  const askedChosen =
    (asked.userIds?.length ?? 0) +
      (asked.departmentIds?.length ?? 0) +
      (asked.groupIds?.length ?? 0) +
      (asked.identifiers?.length ?? 0) >
    0
  const preview = useQuery({
    ...assignmentPreviewQuery(courseId, asked),
    enabled: askedChosen && !assign.isSuccess,
  })
  const plan =
    chosen && settled && !preview.isPlaceholderData && !preview.isError ? preview.data : undefined

  const today = vnDay(new Date())
  const past = dueDate !== '' && dueDate < today

  if (assign.data) return <Result result={assign.data} onClose={onClose} />

  const TABS = [
    { value: 'users', label: 'Người dùng', count: users.length },
    { value: 'departments', label: 'Phòng ban', count: departmentIds.length },
    { value: 'groups', label: 'Nhóm', count: groupIds.length },
    { value: 'file', label: 'Nhập Excel', count: file?.people.length ?? 0 },
  ] as const

  return (
    <Dialog open onOpenChange={(open) => !open && !assign.isPending && onClose()}>
      <DialogContent title="Chỉ định người học" className="h-[720px] w-[640px]">
        <DialogBody>
          <p className="text-[13px] leading-5 text-muted-foreground">
            Người được chỉ định thấy khóa trong “Khóa học của tôi” ngay. Không cần duyệt.
          </p>
          <div className="w-fit">
            <SegmentedControl<Tab>
              label="Chọn người học theo"
              options={TABS.map(({ value, label, count }) => ({
                value,
                label,
                content: (
                  <>
                    {label}
                    {count ? (
                      <span className="text-xs font-medium text-primary-700">{count}</span>
                    ) : null}
                  </>
                ),
              }))}
              value={tab}
              onChange={setTab}
              itemClassName="gap-2 px-3.5 text-sm font-medium aria-pressed:font-semibold"
            />
          </div>

          {/* Takes the room left, so that the dialog keeps its height whatever the tab. */}
          <div className="flex min-h-60 flex-1 flex-col gap-3">
            {tab === 'users' ? (
              <UsersTab courseId={courseId} chosen={users} onChange={setUsers} />
            ) : tab === 'departments' ? (
              <DepartmentsTab
                chosen={departmentIds}
                onChange={setDepartmentIds}
                includeSub={includeSub}
                onIncludeSubChange={setIncludeSub}
              />
            ) : tab === 'groups' ? (
              <div className="min-h-0 flex-1 overflow-y-auto rounded-xl border p-1">
                <GroupPicker value={groupIds} onChange={setGroupIds} />
              </div>
            ) : (
              <FileTab file={file} onChange={setFile} unmatched={plan?.unmatched ?? []} />
            )}
          </div>

          <FormField
            id={`${uid}-due`}
            label="Hạn hoàn thành"
            error={past ? 'Hạn hoàn thành không được ở quá khứ.' : undefined}
            hint="Để trống nếu không giới hạn thời gian. Áp dụng cho người được chỉ định lần này."
          >
            <Input
              id={`${uid}-due`}
              type="date"
              min={today}
              value={dueDate}
              aria-invalid={past}
              aria-describedby={past ? `${uid}-due-error` : `${uid}-due-hint`}
              onChange={(e) => setDueDate(e.target.value)}
            />
          </FormField>

          <div aria-live="polite">
            <Summary
              chosen={chosen}
              plan={plan}
              error={preview.isError ? preview.error : null}
              onRetry={() => void preview.refetch()}
            />
          </div>
          {assign.isError ? (
            <p role="alert" className="text-[13px] leading-5 text-primary-700">
              {errorMessage(assign.error)}
            </p>
          ) : null}
        </DialogBody>
        <DialogFooter>
          <DialogClose asChild>
            <Button
              variant="outline"
              size="m"
              className="border-input bg-surface"
              disabled={assign.isPending}
            >
              Hủy
            </Button>
          </DialogClose>
          <Button
            size="m"
            disabled={!plan?.assigned || past || assign.isPending}
            onClick={() => assign.mutate({ ...people, dueDate: dueDate || null })}
          >
            {assign.isPending
              ? 'Đang chỉ định…'
              : plan?.assigned
                ? `Chỉ định ${plan.assigned} người`
                : 'Chỉ định'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

/** The parts of a result worth a word, as sentences. */
function details(result: AssignResult): string[] {
  const already = result.skipped.filter((s) => s.reason === 'ALREADY_ASSIGNED').length
  const disabled = result.skipped.length - already
  return [
    result.converted &&
      `${result.converted} người đang tự đăng ký chuyển sang Chỉ định, giữ nguyên tiến độ.`,
    result.restored && `${result.restored} người đã bị gỡ học tiếp từ tiến độ cũ.`,
    already && `${already} người đã được chỉ định trước đó được bỏ qua, giữ hạn cũ.`,
    disabled && `${disabled} tài khoản đã bị khóa được bỏ qua.`,
    result.unmatched.length && `${result.unmatched.length} dòng trong tệp không khớp ai.`,
  ].filter((text) => typeof text === 'string')
}

function Summary({
  chosen,
  plan,
  error,
  onRetry,
}: {
  chosen: boolean
  plan: AssignResult | undefined
  error: Error | null
  onRetry: () => void
}) {
  return (
    <div
      className={cn(
        'min-h-[72px] rounded-xl p-3.5 text-[13px] leading-5',
        chosen ? 'bg-brand-subtle' : 'bg-subtle',
      )}
    >
      {!chosen ? (
        <p className="text-muted-foreground">
          Chưa chọn ai. Có thể kết hợp người dùng, phòng ban và tệp Excel trong một lần.
        </p>
      ) : error ? (
        <p role="alert" className="text-primary-700">
          {errorMessage(error)}{' '}
          <button type="button" className="font-semibold underline" onClick={onRetry}>
            Thử lại
          </button>
        </p>
      ) : plan ? (
        <>
          <p className="text-sm leading-[21px] font-semibold text-primary-700">
            {plan.assigned ? `Sẽ chỉ định ${plan.assigned} người` : 'Không có ai để chỉ định'}
          </p>
          {details(plan).map((text) => (
            <p key={text}>{text}</p>
          ))}
        </>
      ) : (
        <p className="text-muted-foreground">Đang tính số người…</p>
      )}
    </div>
  )
}

function Chips({
  label,
  items,
  onRemove,
}: {
  label: string
  items: { id: string; name: string }[]
  onRemove: (id: string) => void
}) {
  if (items.length === 0) return null
  return (
    <ul aria-label={label} className="flex max-h-24 shrink-0 flex-wrap gap-1.5 overflow-y-auto">
      {items.map((item) => (
        <li
          key={item.id}
          className="flex h-7 items-center gap-1 rounded-full border border-brand-border bg-brand-subtle pr-1 pl-2.5 text-xs font-medium text-primary-700"
        >
          {item.name}
          <button
            type="button"
            aria-label={`Bỏ ${item.name}`}
            className="flex size-5 items-center justify-center rounded-full outline-none hover:bg-primary/10 focus-visible:ring-3 focus-visible:ring-ring/50"
            onClick={() => onRemove(item.id)}
          >
            <X aria-hidden className="size-3" />
          </button>
        </li>
      ))}
    </ul>
  )
}

function enrollmentNote(user: AssignableUser): string | null {
  if (user.enrollmentStatus === 'REMOVED') return 'Đã gỡ'
  if (user.enrollmentType === 'ASSIGNED') return 'Đã chỉ định'
  return user.enrollmentType === 'SELF' ? 'Tự đăng ký' : null
}

function UsersTab({
  courseId,
  chosen,
  onChange,
}: {
  courseId: string
  chosen: AssignableUser[]
  onChange: (users: AssignableUser[]) => void
}) {
  const [q, setQ] = useState('')
  const found = useQuery(assignableUsersQuery(courseId, q))
  return (
    <>
      <SearchBox
        value={q}
        placeholder="Tìm theo tên, email, mã nhân viên…"
        className="sm:w-full"
        onChange={setQ}
      />
      {q ? (
        <Box className="max-h-none min-h-24 flex-1">
          {found.data?.length ? (
            <ul className={cn(found.isPlaceholderData && 'opacity-60')}>
              {found.data.map((user) => {
                const checked = chosen.some((u) => u.id === user.id)
                const assigned =
                  user.enrollmentType === 'ASSIGNED' && user.enrollmentStatus !== 'REMOVED'
                return (
                  <li key={user.id}>
                    <label className="flex items-center gap-3 rounded-lg px-2 py-1.5 hover:bg-muted has-disabled:opacity-60">
                      <Checkbox
                        checked={checked || assigned}
                        disabled={assigned}
                        onCheckedChange={(next) =>
                          onChange(
                            next === true
                              ? [...chosen, user]
                              : chosen.filter((u) => u.id !== user.id),
                          )
                        }
                      />
                      <Person name={user.fullName}>
                        {[user.email, user.departmentName].filter(Boolean).join(' · ')}
                      </Person>
                      <span className="shrink-0 text-xs text-muted-foreground">
                        {enrollmentNote(user)}
                      </span>
                    </label>
                  </li>
                )
              })}
              {found.data.length === ASSIGNABLE_LIMIT ? (
                <li className="px-2 py-2 text-center text-xs text-muted-foreground">
                  Chỉ hiện {ASSIGNABLE_LIMIT} người đầu tiên. Nhập thêm để thu hẹp kết quả.
                </li>
              ) : null}
            </ul>
          ) : (
            <Empty>
              {found.isError
                ? 'Không tải được danh sách người dùng.'
                : found.data
                  ? 'Không tìm thấy ai phù hợp.'
                  : 'Đang tải…'}
            </Empty>
          )}
        </Box>
      ) : null}
      <Chips
        label="Người đã chọn"
        items={chosen.map((u) => ({ id: u.id, name: u.fullName }))}
        onRemove={(id) => onChange(chosen.filter((u) => u.id !== id))}
      />
    </>
  )
}

function DepartmentsTab({
  chosen,
  onChange,
  includeSub,
  onIncludeSubChange,
}: {
  chosen: string[]
  onChange: (ids: string[]) => void
  includeSub: boolean
  onIncludeSubChange: (includeSub: boolean) => void
}) {
  const id = useId()
  const [q, setQ] = useState('')
  const departments = useQuery(departmentsQuery).data ?? []
  return (
    <>
      <SearchBox
        value={q}
        placeholder="Tìm phòng ban…"
        className="sm:w-full"
        onChange={setQ}
      />
      <DepartmentPicker
        label="Phòng ban được chỉ định"
        value={chosen}
        onChange={(ids) => ids.length <= MAX_DEPARTMENTS && onChange(ids)}
        includeSub={includeSub}
        q={q}
        showUsers
        className="max-h-none min-h-24 flex-1"
      />
      <div className="flex items-center gap-2.5">
        <Checkbox
          id={id}
          checked={includeSub}
          onCheckedChange={(checked) => onIncludeSubChange(checked === true)}
        />
        <label htmlFor={id} className="text-sm leading-[21px]">
          Gồm cả phòng ban con
        </label>
      </div>
      <Chips
        label="Phòng ban đã chọn"
        items={departments
          .filter((d) => chosen.includes(d.id))
          .map((d) => ({ id: d.id, name: d.name }))}
        onRemove={(removed) => onChange(chosen.filter((c) => c !== removed))}
      />
    </>
  )
}

/** Figma 339:16796. Read in the browser; only the emails are sent. */
function FileTab({
  file,
  onChange,
  unmatched,
}: {
  file: PeopleFile | null
  onChange: (file: PeopleFile | null) => void
  unmatched: string[]
}) {
  const input = useRef<HTMLInputElement>(null)
  const [error, setError] = useState<string | null>(null)
  const [reading, setReading] = useState(false)

  async function read(picked: File) {
    setError(null)
    setReading(true)
    try {
      onChange({ name: picked.name, people: await readPeopleFile(picked) })
    } catch (e) {
      onChange(null)
      setError(e instanceof PeopleFileError ? e.message : 'Không đọc được tệp này.')
    } finally {
      setReading(false)
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-dashed border-input p-4">
        <FileSpreadsheet aria-hidden className="size-6 shrink-0 text-muted-foreground" />
        <div className="min-w-0 flex-1 text-sm leading-[21px]">
          <p className="truncate font-semibold">{file ? file.name : 'Tệp Excel (.xlsx)'}</p>
          <p className="text-[13px] leading-5 text-muted-foreground">
            {file
              ? `${file.people.length} người trong cột Email.`
              : 'Cần một cột tên “Email”, mỗi dòng một người, tối đa 2.000 người.'}
          </p>
        </div>
        {file ? (
          <Button variant="ghost" size="s" onClick={() => onChange(null)}>
            Bỏ tệp
          </Button>
        ) : null}
        <Button
          variant="outline"
          size="s"
          className="border-input bg-surface"
          disabled={reading}
          onClick={() => input.current?.click()}
        >
          {reading ? 'Đang đọc…' : file ? 'Chọn tệp khác' : 'Chọn tệp'}
        </Button>
        <input
          ref={input}
          type="file"
          accept=".xlsx"
          hidden
          onChange={(e) => {
            const picked = e.target.files?.[0]
            e.target.value = '' // the same file can be picked again after a change
            if (picked) void read(picked)
          }}
        />
      </div>
      {error ? (
        <p role="alert" className="text-[13px] leading-5 text-destructive">
          {error}
        </p>
      ) : null}
      {file ? <Unmatched rows={unmatched} /> : null}
    </div>
  )
}

function Unmatched({ rows }: { rows: string[] }) {
  if (rows.length === 0) return null
  return (
    <div className="rounded-xl bg-warning-subtle p-3.5 text-[13px] leading-5">
      <p className="font-semibold text-warning">{rows.length} dòng không khớp tài khoản nào</p>
      <ul className="mt-1 max-h-28 overflow-y-auto wrap-anywhere">
        {rows.map((row) => (
          <li key={row}>{row}</li>
        ))}
      </ul>
    </div>
  )
}

/** Figma 339:17232. */
function Result({ result, onClose }: { result: AssignResult; onClose: () => void }) {
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        title={
          result.assigned
            ? `Đã chỉ định ${result.assigned} người`
            : 'Không có ai được chỉ định thêm'
        }
      >
        <DialogBody>
          <div className="flex flex-col gap-1 text-sm leading-[21px]">
            {result.created ? <p>{result.created} người mới được thêm vào khóa.</p> : null}
            {details(result).map((text) => (
              <p key={text}>{text}</p>
            ))}
          </div>
          {result.skipped.length ? (
            <section aria-label="Người được bỏ qua">
              <h3 className="mb-1.5 text-sm font-semibold">Được bỏ qua</h3>
              <Box>
                <ul>
                  {result.skipped.map((s) => (
                    <li key={s.userId} className="flex items-center gap-3 px-2 py-1.5">
                      <Person name={s.fullName}>{s.email}</Person>
                      <span className="shrink-0 text-xs text-muted-foreground">
                        {s.reason === 'ALREADY_ASSIGNED' ? 'Đã chỉ định' : 'Tài khoản bị khóa'}
                      </span>
                    </li>
                  ))}
                </ul>
              </Box>
            </section>
          ) : null}
          <Unmatched rows={result.unmatched} />
        </DialogBody>
        <DialogFooter>
          <Button size="m" onClick={onClose}>
            Xong
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

const Box = ({ className, children }: { className?: string; children: ReactNode }) => (
  <div className={cn('max-h-56 overflow-y-auto rounded-xl border p-1.5', className)}>
    {children}
  </div>
)

const Empty = ({ children }: { children: ReactNode }) => (
  <p className="px-2 py-6 text-center text-[13px] leading-5 text-muted-foreground">{children}</p>
)
