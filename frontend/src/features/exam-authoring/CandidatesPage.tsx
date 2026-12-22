import { useState, type FormEvent, type ReactNode } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { X } from 'lucide-react'

import { Person } from '@/components/app/Person'
import { SearchBox } from '@/components/app/course/Toolbar'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { GroupPicker } from '@/features/admin-groups/GroupPicker'
import { authoringCoursesQuery } from '@/features/authoring/api'
import { FormCard } from '@/features/authoring/CourseForm'
import { DepartmentPicker } from '@/features/authoring/DepartmentPicker'
import { LeaveGuard } from '@/features/authoring/LeaveGuard'
import { SaveFailedToast } from '@/features/authoring/SaveFailedToast'
import { useSaveFailure } from '@/features/authoring/use-save-failure'
import { cn } from '@/lib/utils'

import {
  examPeopleQuery,
  PEOPLE_LIMIT,
  useSaveExam,
  type AuthoringExam,
  type ExamPerson,
} from './api'
import { examError, isConflict, isLocked } from './errors'
import {
  ConflictNotice,
  ExamHeader,
  ExamPage,
  LockedNotice,
  OwnerOnlyNotice,
  type ExamPageProps,
} from './ExamPage'

type Course = { id: string; title: string; candidateCount: number }
type Targets = {
  courses: Course[]
  departmentIds: string[]
  groupIds: string[]
  people: ExamPerson[]
}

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

/**
 * SCR-I11, tab "Thí sinh" (UC-20 step 4). Figma 349:19962 asks in a dialog; here the whole list is
 * one form, as it is saved whole. User groups (UC-22) are ticked from the whole list.
 */
export function CandidatesPage({ examId }: { examId: string }) {
  return (
    <ExamPage examId={examId}>{(props) => <Editor key={props.etag} {...props} />}</ExamPage>
  )
}

function Editor({ exam, etag, reload, notice, setNotice }: ExamPageProps) {
  const save = useSaveExam(exam.id)
  const [saved] = useState(() => toTargets(exam))
  const [targets, setTargets] = useState(saved)
  const { failure, clear, showError } = useSaveFailure()
  /** Candidates are the owner's to choose (22/12/2026). */
  const owner = exam.myRole === 'OWNER'
  const locked = isLocked(exam) || !owner
  const isDirty = JSON.stringify(idsOf(targets)) !== JSON.stringify(idsOf(saved))
  const change = (patch: Partial<Targets>) => setTargets((now) => ({ ...now, ...patch }))

  async function submit(event: FormEvent) {
    event.preventDefault()
    setNotice(null)
    clear()
    try {
      const next = await save.mutateAsync({ assignees: idsOf(targets), etag })
      setNotice(`Đã lưu: ${next.exam.candidateCount} thí sinh.`)
    } catch (error) {
      if (isConflict(error)) return window.scrollTo({ top: 0 })
      showError(error as Error, examError(error))
    }
  }

  return (
    // The search boxes are forms too, so this one cannot be around them.
    <div>
      <SaveFailedToast failure={failure} title="Chưa lưu được thí sinh" onClose={clear} />
      <LeaveGuard isDirty={() => isDirty} of="danh sách thí sinh" />
      <ExamHeader exam={exam} notice={notice} setNotice={setNotice} isDirty={isDirty}>
        {owner ? (
          <form onSubmit={(event) => void submit(event)}>
            <Button type="submit" size="m" disabled={locked || save.isPending || !isDirty}>
              {save.isPending ? 'Đang lưu…' : 'Lưu thay đổi'}
            </Button>
          </form>
        ) : null}
      </ExamHeader>
      {owner ? null : <OwnerOnlyNotice what="Danh sách thí sinh" />}
      <ConflictNotice error={save.error} reload={reload} />
      <LockedNotice exam={exam} />
      <p className="mb-4 text-sm" aria-live="polite">
        <strong className="font-semibold">{exam.candidateCount} thí sinh</strong>
        <span className="ml-2 text-muted-foreground">
          {isDirty
            ? 'theo bản đã lưu. Lưu thay đổi để tính lại.'
            : 'Người có mặt trong nhiều nhóm chỉ tính một lần.'}
        </span>
      </p>
      <div className="grid items-start gap-5 xl:grid-cols-2">
        <FormCard
          title="Theo khóa học"
          hint="Người đang học hoặc đã học xong khóa, kể cả người vào khóa sau này."
        >
          <CoursesField
            value={targets.courses}
            own={exam.course}
            disabled={locked}
            onChange={(courses) => change({ courses })}
          />
        </FormCard>
        <FormCard
          title="Theo phòng ban"
          hint="Gồm cả phòng ban con và người chuyển đến sau này."
        >
          <fieldset disabled={locked} className="min-w-0">
            <DepartmentPicker
              label="Phòng ban được gán"
              value={targets.departmentIds}
              showUsers
              onChange={(departmentIds) =>
                departmentIds.length <= MAX_TARGETS && change({ departmentIds })
              }
            />
          </fieldset>
        </FormCard>
        <FormCard
          title="Theo nhóm người dùng"
          hint="Nhóm động gồm cả người thỏa tiêu chí sau này."
        >
          <GroupPicker
            value={targets.groupIds}
            disabled={locked}
            max={MAX_TARGETS}
            onChange={(groupIds) => change({ groupIds })}
          />
        </FormCard>
        <div>
          <FormCard title="Từng người" hint="Dùng cho thí sinh không thuộc khóa, phòng ban hay nhóm trên.">
            <PeopleField
              value={targets.people}
              disabled={locked}
              onChange={(people) => change({ people })}
            />
          </FormCard>
        </div>
      </div>
    </div>
  )
}

function CoursesField({
  value,
  own,
  disabled,
  onChange,
}: {
  value: Course[]
  /** The exam's own course, offered first. */
  own: AuthoringExam['course']
  disabled: boolean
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
        onRemove={disabled ? undefined : (id) => onChange(value.filter((c) => c.id !== id))}
      />
      {disabled ? null : (
        <>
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
      )}
    </>
  )
}

function PeopleField({
  value,
  disabled,
  onChange,
}: {
  value: ExamPerson[]
  disabled: boolean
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
        onRemove={disabled ? undefined : (id) => onChange(value.filter((p) => p.id !== id))}
      />
      {disabled ? null : (
        <SearchBox
          value={q}
          placeholder="Tìm theo tên, email, mã nhân viên…"
          className="sm:w-full"
          onChange={setQ}
        />
      )}
      {q && !disabled ? (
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
  onRemove?: (id: string) => void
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
          {onRemove ? (
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={`Bỏ ${item.name}`}
              onClick={() => onRemove(item.id)}
            >
              <X aria-hidden />
            </Button>
          ) : null}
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
