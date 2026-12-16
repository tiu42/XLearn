import { useId, useState } from 'react'
import { Link } from '@tanstack/react-router'
import { Check, ChevronDown, ChevronRight, Lock, Play } from 'lucide-react'

import { formatDuration } from '@/components/app/course/format'
import { cn } from '@/lib/utils'

import type { CourseDetail, LessonOutline, ModuleOutline } from '../api'
import { hasStarted, lessonCountText, lessonLabels, lessonMeta, membership } from './outline'

/** Figma 318:18049. */
export function Curriculum({ course }: { course: CourseDetail }) {
  const { modules } = course
  // Q-19: a short course has one default module, which learners do not see.
  const flat = modules.length === 1 && modules[0].isDefault
  const resumeId = membership(course)?.resumeLessonId
  const [open, setOpen] = useState<ReadonlySet<string>>(() => {
    const current = modules.find((m) => m.lessons.some((l) => l.id === resumeId)) ?? modules[0]
    return new Set(current ? [current.id] : [])
  })

  function toggle(id: string) {
    const next = new Set(open)
    if (!next.delete(id)) next.add(id)
    setOpen(next)
  }

  return (
    <section className="overflow-hidden rounded-2xl border bg-card">
      <header className="flex flex-wrap items-center justify-between gap-x-4 px-5 pt-5 pb-3">
        <h2 className="text-lg leading-[26px] font-semibold tracking-[-0.18px]">Mục lục</h2>
        <p className="text-[13px] leading-5 text-muted-foreground">
          {flat || modules.length === 0 ? null : `${modules.length} chương · `}
          {lessonCountText(course, 'bài')}
        </p>
      </header>
      {modules.length === 0 ? (
        <p className="border-t px-5 py-8 text-center text-sm text-muted-foreground">
          Khóa học chưa có bài học nào.
        </p>
      ) : null}
      {modules.map((module, i) =>
        flat ? (
          <div key={module.id} className="border-t pt-3">
            <Lessons course={course} module={module} />
          </div>
        ) : (
          <ModuleSection
            key={module.id}
            course={course}
            module={module}
            number={i + 1}
            open={open.has(module.id)}
            onToggle={() => toggle(module.id)}
          />
        ),
      )}
    </section>
  )
}

function moduleMeta(module: ModuleOutline, member: boolean): string {
  const total = module.lessons.length
  const done = module.lessons.filter((l) => l.progressStatus === 'COMPLETED').length
  const minutes = module.lessons.reduce((sum, l) => sum + (l.estimatedMinutes ?? 0), 0)
  const count = member ? `${done}/${total} bài` : `${total} bài`
  if (member && done === total) return `${count} · Hoàn thành`
  return minutes ? `${count} · ${formatDuration(minutes)}` : count
}

function ModuleSection({
  course,
  module,
  number,
  open,
  onToggle,
}: {
  course: CourseDetail
  module: ModuleOutline
  number: number
  open: boolean
  onToggle: () => void
}) {
  const id = useId()
  const Chevron = open ? ChevronDown : ChevronRight
  return (
    <div className="border-t">
      <h3>
        <button
          type="button"
          aria-expanded={open}
          aria-controls={id}
          onClick={onToggle}
          className="flex min-h-[60px] w-full items-center gap-3 px-4 py-2 text-left outline-none hover:bg-background focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset"
        >
          <Chevron aria-hidden className="size-[18px] shrink-0" />
          <span className="flex min-w-0 flex-1 flex-col gap-0.5">
            <span className="text-xs leading-4 font-medium text-muted-foreground uppercase">
              Chương {number}
            </span>
            <span className="text-base leading-6 font-semibold">{module.title}</span>
          </span>
          <span className="shrink-0 text-[13px] leading-5 text-muted-foreground">
            {moduleMeta(module, membership(course) !== null)}
          </span>
        </button>
      </h3>
      <div id={id} hidden={!open}>
        <Lessons course={course} module={module} />
      </div>
    </div>
  )
}

type RowState = 'done' | 'current' | 'todo' | 'locked'

function Lessons({ course, module }: { course: CourseDetail; module: ModuleOutline }) {
  const member = membership(course)
  const labels = lessonLabels(course)
  const titles = new Map(course.modules.flatMap((m) => m.lessons).map((l) => [l.id, l.title]))
  const currentId = member && hasStarted(course) ? member.resumeLessonId : null

  function state(lesson: LessonOutline): RowState {
    if (lesson.progressStatus === 'COMPLETED') return 'done'
    if (lesson.locked) return 'locked'
    return lesson.id === currentId ? 'current' : 'todo'
  }

  return (
    <ul className="flex flex-col gap-1 px-3 pb-3">
      {module.lessons.map((lesson) => (
        <li key={lesson.id}>
          <LessonRow
            slug={course.slug}
            lesson={lesson}
            label={labels.get(lesson.id) ?? ''}
            state={state(lesson)}
            prerequisite={
              lesson.prerequisiteLessonId ? titles.get(lesson.prerequisiteLessonId) : undefined
            }
            canOpen={member !== null && !lesson.locked}
          />
        </li>
      ))}
    </ul>
  )
}

const ICON: Record<RowState, { Icon: typeof Check; className: string }> = {
  done: { Icon: Check, className: 'bg-success-subtle text-success' },
  current: { Icon: Play, className: 'bg-primary text-primary-foreground' },
  todo: { Icon: Play, className: 'border-[1.5px] border-input bg-surface text-text-secondary' },
  locked: { Icon: Lock, className: 'bg-subtle text-muted-foreground' },
}

/** Figma Lesson Row (173:2171). Only learners of the course can open a lesson. */
function LessonRow({
  slug,
  lesson,
  label,
  state,
  prerequisite,
  canOpen,
}: {
  slug: string
  lesson: LessonOutline
  label: string
  state: RowState
  prerequisite: string | undefined
  canOpen: boolean
}) {
  const { Icon, className } = ICON[state]
  const row = cn(
    'flex min-h-14 items-center gap-3 rounded-[10px] px-4 py-1.5',
    state === 'current' && 'bg-brand-subtle',
    state === 'locked' && 'text-muted-foreground',
  )
  const content = (
    <>
      <span
        className={cn('flex size-7 shrink-0 items-center justify-center rounded-full', className)}
      >
        <Icon aria-hidden className="size-[13px]" />
      </span>
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="text-sm leading-[21px] font-semibold">
          {label} · {lesson.title}
        </span>
        <span className="text-[13px] leading-5 text-muted-foreground">
          {lessonMeta(lesson)}
          {state === 'locked' && prerequisite ? ` · Cần học trước: ${prerequisite}` : null}
        </span>
      </span>
      <span className="flex shrink-0 items-center gap-2 text-xs leading-4 font-medium">
        {state === 'done' ? <span className="text-success">Hoàn thành</span> : null}
        {state === 'current' ? (
          <span className="text-primary-700">
            {lesson.progressStatus === 'IN_PROGRESS' ? 'Đang học' : 'Học tiếp'}
          </span>
        ) : null}
        {state === 'locked' ? 'Chưa mở' : null}
        {canOpen && state !== 'done' ? <ChevronRight aria-hidden className="size-4" /> : null}
      </span>
    </>
  )
  if (!canOpen) return <div className={row}>{content}</div>
  return (
    <Link
      to="/learn/$slug/lessons/$lessonId"
      params={{ slug, lessonId: lesson.id }}
      className={cn(
        row,
        'outline-none focus-visible:ring-3 focus-visible:ring-ring/50',
        state !== 'current' && 'hover:bg-background',
      )}
    >
      {content}
    </Link>
  )
}
