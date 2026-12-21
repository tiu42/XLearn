import { useId, useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Plus, X } from 'lucide-react'

import { Person } from '@/components/app/Person'
import { SearchBox } from '@/components/app/course/Toolbar'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogBody,
  DialogClose,
  DialogContent,
  DialogFooter,
} from '@/components/ui/dialog'
import { errorMessage } from '@/lib/problem'

import {
  instructorsQuery,
  useSetInstructors,
  type AuthoringCourse,
  type AuthoringInstructor,
  type LoadedCourse,
} from './api'

const MAX_INSTRUCTORS = 20

/** UC-15: who teaches the course, one of them the owner. Mounted only while open. */
export function InstructorsDialog({
  course,
  etag,
  me,
  onClose,
  onChanged,
}: {
  course: AuthoringCourse
  etag: string
  me: { id: string; roles: string[] }
  onClose: () => void
  /** `left`: the user can no longer open the course. */
  onChanged: (next: LoadedCourse, left: boolean) => void
}) {
  const radio = useId()
  const [people, setPeople] = useState<AuthoringInstructor[]>(course.instructors)
  const [q, setQ] = useState('')
  const found = useQuery({ ...instructorsQuery(q), placeholderData: keepPreviousData })
  const save = useSetInstructors(course.id)

  const isAdmin = me.roles.includes('ADMIN')
  const wasIn = course.instructors.some((p) => p.id === me.id)
  const leaving = wasIn && !people.some((p) => p.id === me.id)
  const handingOver = !isAdmin && !leaving && !people.some((p) => p.id === me.id && p.isOwner)
  const others = found.data?.filter((p) => !people.some((chosen) => chosen.id === p.id))
  const key = (list: AuthoringInstructor[]) =>
    JSON.stringify(list.map((p) => `${p.id}${p.isOwner}`).sort())
  const changed = key(people) !== key(course.instructors)

  function remove(person: AuthoringInstructor) {
    const rest = people.filter((p) => p.id !== person.id)
    // The next one in the list takes over; the user can pick another.
    setPeople(person.isOwner ? rest.map((p, i) => ({ ...p, isOwner: i === 0 })) : rest)
  }

  function submit() {
    save.mutate(
      { instructors: people.map((p) => ({ userId: p.id, isOwner: p.isOwner })), etag },
      { onSuccess: (next) => onChanged(next, leaving && !isAdmin) },
    )
  }

  return (
    <Dialog open onOpenChange={(open) => !open && !save.isPending && onClose()}>
      <DialogContent title="Giảng viên phụ trách">
        <DialogBody>
          <ul aria-label="Đang phụ trách" className="divide-y rounded-xl border">
            {people.map((person) => (
              <li key={person.id} className="flex items-center gap-3 px-3.5 py-2.5">
                <Person name={person.fullName}>{person.departmentName ?? person.email}</Person>
                <label className="flex shrink-0 items-center gap-2 text-[13px] leading-5">
                  <input
                    type="radio"
                    name={radio}
                    checked={person.isOwner}
                    className="size-4 accent-primary"
                    onChange={() =>
                      setPeople(people.map((p) => ({ ...p, isOwner: p.id === person.id })))
                    }
                  />
                  Phụ trách chính
                </label>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Bỏ ${person.fullName}`}
                  disabled={people.length === 1}
                  onClick={() => remove(person)}
                >
                  <X />
                </Button>
              </li>
            ))}
          </ul>

          <section aria-label="Thêm giảng viên" className="flex flex-col gap-2">
            <SearchBox
              value={q}
              placeholder="Tìm giảng viên theo tên, email…"
              className="sm:w-full"
              onChange={setQ}
            />
            <div className="h-48 overflow-y-auto rounded-xl border p-1.5">
              {others?.length ? (
                <ul>
                  {others.map((person) => (
                    <li key={person.id}>
                      <button
                        type="button"
                        disabled={people.length >= MAX_INSTRUCTORS}
                        className="flex w-full items-center gap-3 rounded-lg px-2 py-1.5 text-left outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset disabled:opacity-60"
                        onClick={() => setPeople([...people, { ...person, isOwner: false }])}
                      >
                        <Person name={person.fullName}>
                          {[person.email, person.departmentName].filter(Boolean).join(' · ')}
                        </Person>
                        <Plus aria-hidden className="size-4 shrink-0 text-muted-foreground" />
                        <span className="sr-only">Thêm</span>
                      </button>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="px-2 py-6 text-center text-[13px] leading-5 text-muted-foreground">
                  {found.isError
                    ? 'Không tải được danh sách giảng viên.'
                    : others
                      ? 'Không còn giảng viên nào phù hợp.'
                      : 'Đang tải…'}
                </p>
              )}
            </div>
          </section>

          {leaving || handingOver ? (
            <p className="rounded-xl bg-warning-subtle p-3.5 text-[13px] leading-5 text-warning">
              {leaving
                ? isAdmin
                  ? 'Bạn sẽ không còn phụ trách khóa này.'
                  : 'Bạn sẽ không còn mở được khóa này. Thay đổi chưa lưu trong trang sẽ mất.'
                : 'Sau khi lưu, chỉ người phụ trách chính mới đổi được giảng viên của khóa.'}
            </p>
          ) : null}
          {save.isError ? (
            <p role="alert" className="text-[13px] leading-5 text-primary-700">
              {errorMessage(save.error)}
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
          <Button size="m" disabled={!changed || save.isPending} onClick={submit}>
            {save.isPending ? 'Đang lưu…' : 'Lưu'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
