import { useState, type ReactNode } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { X } from 'lucide-react'

import { Person } from '@/components/app/Person'
import { SegmentedControl } from '@/components/app/SegmentedControl'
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
import { GroupPicker } from '@/features/admin-groups/GroupPicker'
import { authoringCoursesQuery } from '@/features/authoring/api'
import { DepartmentPicker } from '@/features/authoring/DepartmentPicker'
import { cn } from '@/lib/utils'

import {
  examPeopleQuery,
  PEOPLE_LIMIT,
  useSaveExam,
  type AuthoringExam,
  type ExamPerson,
} from './api'
import { examError, isConflict } from './errors'
import { ConflictNotice, type ExamPageProps } from './ExamPage'

type Course = { id: string; title: string; candidateCount: number }
type Targets = {
  courses: Course[]
  departmentIds: string[]
  groupIds: string[]
  people: ExamPerson[]
}
type Tab = 'courses' | 'departments' | 'groups' | 'people'

const toTargets = ({ targets }: AuthoringExam): Targets => ({
  courses: targets.courses,
  departmentIds: targets.departments.map((d) => d.id),
  groupIds: targets.groups.map((g) => g.id),
  people: targets.people,
})

const idsOf = ({ courses, departmentIds, groupIds, people }: Targets) => ({
  courseIds: courses.map((c) => c.id).sort(),
  departmentIds: [...departmentIds].sort(),
  groupIds: [...groupIds].sort(),
  userIds: people.map((p) => p.id).sort(),
})

const MAX_TARGETS = 100

const HINT: Record<Tab, string> = {
  courses: 'Người đang học hoặc đã học xong khóa, kể cả người vào khóa sau này.',
  departments: 'Gồm cả phòng ban con và người chuyển đến sau này.',
  groups: 'Nhóm động gồm cả người thỏa tiêu chí sau này.',
  people: 'Dùng cho thí sinh không thuộc khóa, phòng ban hay nhóm đã chọn.',
}

/**
 * Who takes the exam (UC-20 step 4, Figma 349:19962): courses, departments, groups and people add
 * up. It opens on what is chosen already, so taking something away is done here too: the list is
 * saved whole. Mounted only while open, keyed by the exam's version.
 */
export function CandidatesDialog({
  exam,
  etag,
  reload,
  onClose,
  onSaved,
}: Pick<ExamPageProps, 'exam' | 'etag' | 'reload'> & {
  onClose: () => void
  onSaved: (candidateCount: number) => void
}) {
  const save = useSaveExam(exam.id)
  const [saved] = useState(() => toTargets(exam))
  const [targets, setTargets] = useState(saved)
  const [tab, setTab] = useState<Tab>('courses')
  const isDirty = JSON.stringify(idsOf(targets)) !== JSON.stringify(idsOf(saved))
  const change = (patch: Partial<Targets>) => setTargets((now) => ({ ...now, ...patch }))

  const TABS: { value: Tab; label: string; count: number }[] = [
    { value: 'courses', label: 'Khóa học', count: targets.courses.length },
    { value: 'departments', label: 'Phòng ban', count: targets.departmentIds.length },
    { value: 'groups', label: 'Nhóm', count: targets.groupIds.length },
    { value: 'people', label: 'Từng người', count: targets.people.length },
  ]

  return (
    <Dialog open onOpenChange={(open) => !open && !save.isPending && onClose()}>
      <DialogContent title="Thêm thí sinh" className="h-[720px] w-[640px]">
        <DialogBody>
          <ConflictNotice error={save.error} reload={reload} />
          <div className="w-fit">
            <SegmentedControl<Tab>
              label="Chọn thí sinh theo"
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
          <p className="text-[13px] leading-5 text-muted-foreground">{HINT[tab]}</p>
          <div className="flex min-h-60 flex-1 flex-col gap-3">
            {tab === 'courses' ? (
              <CoursesField
                value={targets.courses}
                own={exam.course}
                onChange={(courses) => change({ courses })}
              />
            ) : tab === 'departments' ? (
              <DepartmentPicker
                label="Phòng ban được gán"
                value={targets.departmentIds}
                showUsers
                onChange={(departmentIds) =>
                  departmentIds.length <= MAX_TARGETS && change({ departmentIds })
                }
              />
            ) : tab === 'groups' ? (
              <GroupPicker
                value={targets.groupIds}
                max={MAX_TARGETS}
                onChange={(groupIds) => change({ groupIds })}
              />
            ) : (
              <PeopleField value={targets.people} onChange={(people) => change({ people })} />
            )}
          </div>
          {save.isError && !isConflict(save.error) ? (
            <p role="alert" className="text-[13px] leading-5 text-destructive">
              {examError(save.error)}
            </p>
          ) : null}
        </DialogBody>
        <DialogFooter>
          <DialogClose asChild>
            <Button
              variant="outline"
              size="m"
              className="border-input bg-surface"
              disabled={save.isPending}
            >
              Hủy
            </Button>
          </DialogClose>
          <Button
            size="m"
            disabled={!isDirty || save.isPending}
            onClick={() =>
              save.mutate(
                { assignees: idsOf(targets), etag },
                { onSuccess: (next) => onSaved(next.exam.candidateCount) },
              )
            }
          >
            {save.isPending ? 'Đang lưu…' : 'Lưu danh sách'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function CoursesField({
  value,
  own,
  onChange,
}: {
  value: Course[]
  /** The exam's own course, offered first. */
  own: AuthoringExam['course']
  onChange: (courses: Course[]) => void
}) {
  const [q, setQ] = useState('')
  const found = useQuery({
    ...authoringCoursesQuery({ q: q || undefined, limit: PEOPLE_LIMIT }),
    enabled: q !== '',
    placeholderData: keepPreviousData,
  })
  const has = (id: string) => value.some((course) => course.id === id)
  return (
    <>
      <Chosen
        empty="Chưa chọn khóa học nào."
        items={value.map((course) => ({
          id: course.id,
          name: course.title,
          note: `${course.candidateCount} người`,
        }))}
        onRemove={(id) => onChange(value.filter((c) => c.id !== id))}
      />
      {own && !has(own.id) ? (
        <Button
          type="button"
          variant="outline"
          size="s"
          className="w-fit border-input bg-surface"
          onClick={() => onChange([...value, { ...own, candidateCount: 0 }])}
        >
          Thêm người học của khóa này
        </Button>
      ) : null}
      <SearchBox
        value={q}
        placeholder="Tìm khóa học bạn phụ trách…"
        className="sm:w-full"
        onChange={setQ}
      />
      {q ? (
        <Found
          loading={!found.data}
          failed={found.isError}
          stale={found.isPlaceholderData}
          count={found.data?.items.length ?? 0}
        >
          {found.data?.items.map((course) => (
            <Option
              key={course.id}
              checked={has(course.id)}
              onChange={(checked) =>
                onChange(
                  checked
                    ? [
                        ...value,
                        {
                          id: course.id,
                          title: course.title,
                          candidateCount: course.learnerCount,
                        },
                      ].slice(0, MAX_TARGETS)
                    : value.filter((c) => c.id !== course.id),
                )
              }
            >
              <span className="min-w-0 flex-1 text-sm leading-[21px]">
                {course.title}
                <span className="block text-[13px] leading-5 text-muted-foreground">
                  {course.code} · {course.learnerCount} người học
                </span>
              </span>
            </Option>
          ))}
        </Found>
      ) : null}
    </>
  )
}

function PeopleField({
  value,
  onChange,
}: {
  value: ExamPerson[]
  onChange: (people: ExamPerson[]) => void
}) {
  const [q, setQ] = useState('')
  const found = useQuery(examPeopleQuery(q))
  return (
    <>
      <Chosen
        empty="Chưa chọn ai."
        items={value.map((person) => ({
          id: person.id,
          name: person.fullName,
          note: [person.email, person.departmentName].filter(Boolean).join(' · '),
        }))}
        onRemove={(id) => onChange(value.filter((p) => p.id !== id))}
      />
      <SearchBox
        value={q}
        placeholder="Tìm theo tên, email, mã nhân viên…"
        className="sm:w-full"
        onChange={setQ}
      />
      {q ? (
        <Found
          loading={!found.data}
          failed={found.isError}
          stale={found.isPlaceholderData}
          count={found.data?.length ?? 0}
        >
          {found.data?.map((person) => (
            <Option
              key={person.id}
              checked={value.some((p) => p.id === person.id)}
              onChange={(checked) =>
                onChange(checked ? [...value, person] : value.filter((p) => p.id !== person.id))
              }
            >
              <Person name={person.fullName}>
                {[person.email, person.departmentName].filter(Boolean).join(' · ')}
              </Person>
            </Option>
          ))}
        </Found>
      ) : null}
    </>
  )
}

function Chosen({
  items,
  empty,
  onRemove,
}: {
  items: { id: string; name: string; note: string }[]
  empty: string
  onRemove: (id: string) => void
}) {
  if (items.length === 0) {
    return <p className="text-[13px] leading-5 text-muted-foreground">{empty}</p>
  }
  return (
    <ul className="max-h-72 divide-y overflow-y-auto rounded-xl border">
      {items.map((item) => (
        <li key={item.id} className="flex items-center gap-3 py-1.5 pr-1.5 pl-3">
          <span className="min-w-0 flex-1 text-sm leading-[21px] font-semibold wrap-anywhere">
            {item.name}
            <span className="block text-[13px] leading-5 font-normal text-muted-foreground">
              {item.note}
            </span>
          </span>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            aria-label={`Bỏ ${item.name}`}
            onClick={() => onRemove(item.id)}
          >
            <X aria-hidden />
          </Button>
        </li>
      ))}
    </ul>
  )
}

function Option({
  checked,
  onChange,
  children,
}: {
  checked: boolean
  onChange: (checked: boolean) => void
  children: ReactNode
}) {
  return (
    <li>
      <label className="flex items-center gap-3 rounded-lg px-2 py-1.5 hover:bg-muted">
        <Checkbox checked={checked} onCheckedChange={(next) => onChange(next === true)} />
        {children}
      </label>
    </li>
  )
}

function Found({
  loading,
  failed,
  stale,
  count,
  children,
}: {
  loading: boolean
  failed: boolean
  stale: boolean
  count: number
  children: ReactNode
}) {
  return (
    <div className="max-h-72 overflow-y-auto rounded-xl border p-1.5">
      {count ? (
        <ul className={cn(stale && 'opacity-60')}>{children}</ul>
      ) : (
        <p role="status" className="px-2 py-5 text-center text-[13px] text-muted-foreground">
          {failed ? 'Không tải được danh sách.' : loading ? 'Đang tải…' : 'Không tìm thấy kết quả.'}
        </p>
      )}
      {count >= PEOPLE_LIMIT ? (
        <p className="px-2 py-2 text-center text-xs text-muted-foreground">
          Chỉ hiện {PEOPLE_LIMIT} kết quả đầu tiên. Nhập thêm để thu hẹp.
        </p>
      ) : null}
    </div>
  )
}
