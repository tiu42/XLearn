import { useId, useState, type ReactNode } from 'react'
import { Link } from '@tanstack/react-router'
import { Check, ChevronDown, ChevronRight, Lock, Play } from 'lucide-react'

import { formatDuration } from '@/components/app/course/format'
import { MarqueeText } from '@/components/app/MarqueeText'
import { Pill } from '@/components/app/course/Pill'
import { cn } from '@/lib/utils'

import type { CourseDetail, LessonOutline, ModuleOutline } from '../api'
import { isFlat, lessonLabels, lessonMeta, membership } from './outline'

type OutlineListProps = {
  course: CourseDetail
  /** The lesson to highlight: the one to continue, or the one on screen (compact). */
  currentId: string | null
  /** Its module starts open; the first module when null. */
  initiallyOpenId?: string | null
  /** The side panel of the lesson page (Figma 318:18455): no borders, one line per title,
   *  which runs under the pointer when it is cut. */
  compact?: boolean
  onNavigate?: () => void
  /** Opens any lesson through this instead of a link (preview of the course). */
  onOpenLesson?: (lessonId: string) => void
}

/** Modules and lessons of a course, on its page and beside a lesson. */
export function OutlineList({
  course,
  currentId,
  initiallyOpenId = currentId,
  compact = false,
  onNavigate,
  onOpenLesson,
}: OutlineListProps) {
  const { modules } = course
  const moduleOf = (id: string | null) => modules.find((m) => m.lessons.some((l) => l.id === id))?.id
  const [open, setOpen] = useState<ReadonlySet<string>>(() => {
    const first = moduleOf(initiallyOpenId) ?? modules[0]?.id
    return new Set(first ? [first] : [])
  })

  // Moving on to a lesson of another module opens that module.
  const [shownId, setShownId] = useState(currentId)
  if (shownId !== currentId) {
    setShownId(currentId)
    const current = moduleOf(currentId)
    if (current && !open.has(current)) setOpen(new Set([...open, current]))
  }

  function toggle(id: string) {
    const next = new Set(open)
    if (!next.delete(id)) next.add(id)
    setOpen(next)
  }

  return modules.map((module, i) => {
    const lessons = (
      <Lessons
        course={course}
        module={module}
        currentId={currentId}
        compact={compact}
        onNavigate={onNavigate}
        onOpenLesson={onOpenLesson}
      />
    )
    return isFlat(course) ? (
      <div key={module.id} className={cn(!compact && 'border-t pt-3')}>
        {lessons}
      </div>
    ) : (
      <ModuleSection
        key={module.id}
        course={course}
        module={module}
        number={i + 1}
        open={open.has(module.id)}
        compact={compact}
        onToggle={() => toggle(module.id)}
      >
        {lessons}
      </ModuleSection>
    )
  })
}

function moduleMeta(module: ModuleOutline, member: boolean, compact: boolean): string {
  const total = module.lessons.length
  const done = module.lessons.filter((l) => l.progressStatus === 'COMPLETED').length
  const minutes = module.lessons.reduce((sum, l) => sum + (l.estimatedMinutes ?? 0), 0)
  const count = member ? `${done}/${total} bài` : `${total} bài`
  if (compact) return count
  if (member && done === total) return `${count} · Hoàn thành`
  return minutes ? `${count} · ${formatDuration(minutes)}` : count
}

function ModuleSection({
  course,
  module,
  number,
  open,
  compact,
  onToggle,
  children,
}: {
  course: CourseDetail
  module: ModuleOutline
  number: number
  open: boolean
  compact: boolean
  onToggle: () => void
  children: ReactNode
}) {
  const id = useId()
  const Chevron = open ? ChevronDown : ChevronRight
  return (
    <div className={cn(!compact && 'border-t')}>
      <h3>
        <button
          type="button"
          aria-expanded={open}
          aria-controls={id}
          onClick={onToggle}
          className={cn(
            'flex min-h-[60px] w-full items-center gap-3 px-4 py-2 text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset',
            compact ? 'rounded-[10px] hover:bg-subtle' : 'hover:bg-background',
          )}
        >
          <Chevron aria-hidden className="size-[18px] shrink-0" />
          <span className="flex min-w-0 flex-1 flex-col gap-0.5">
            <span className="text-xs leading-4 font-medium text-muted-foreground uppercase">
              Chương {number}
            </span>
            <span className="text-base leading-6 font-semibold">
              {compact ? <MarqueeText text={module.title} /> : module.title}
            </span>
          </span>
          <span className="shrink-0 text-[13px] leading-5 text-muted-foreground">
            {moduleMeta(module, membership(course) !== null, compact)}
          </span>
        </button>
      </h3>
      <div id={id} hidden={!open}>
        {children}
      </div>
    </div>
  )
}

type RowState = 'done' | 'current' | 'todo' | 'locked'

function Lessons({
  course,
  module,
  currentId,
  compact,
  onNavigate,
  onOpenLesson,
}: {
  course: CourseDetail
  module: ModuleOutline
  currentId: string | null
  compact: boolean
  onNavigate: (() => void) | undefined
  onOpenLesson: ((lessonId: string) => void) | undefined
}) {
  const member = membership(course)
  const labels = lessonLabels(course)
  const titles = new Map(course.modules.flatMap((m) => m.lessons).map((l) => [l.id, l.title]))

  function state(lesson: LessonOutline): RowState {
    // Beside a lesson, "current" is the one on screen, finished or not.
    if (compact && lesson.id === currentId) return 'current'
    if (lesson.progressStatus === 'COMPLETED') return 'done'
    if (lesson.locked) return 'locked'
    return lesson.id === currentId ? 'current' : 'todo'
  }

  return (
    <ul className={cn('flex flex-col gap-1', compact ? 'pb-1' : 'px-3 pb-3')}>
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
            canOpen={onOpenLesson !== undefined || (member !== null && !lesson.locked)}
            compact={compact}
            onNavigate={onNavigate}
            onOpen={onOpenLesson && (() => onOpenLesson(lesson.id))}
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
  compact,
  onNavigate,
  onOpen,
}: {
  slug: string
  lesson: LessonOutline
  label: string
  state: RowState
  prerequisite: string | undefined
  canOpen: boolean
  compact: boolean
  onNavigate: (() => void) | undefined
  onOpen: (() => void) | undefined
}) {
  const { Icon, className } = ICON[state]
  const row = cn(
    'flex min-h-14 items-center gap-3 rounded-[10px] px-4 py-1.5',
    state === 'current' && 'bg-brand-subtle',
    state === 'locked' && 'text-muted-foreground',
  )
  const title = `${label} · ${lesson.title}`
  const meta =
    lessonMeta(lesson) +
    (state === 'locked' && prerequisite ? ` · Cần học trước: ${prerequisite}` : '')
  const content = (
    <>
      <span
        className={cn('flex size-7 shrink-0 items-center justify-center rounded-full', className)}
      >
        <Icon aria-hidden className="size-[13px]" />
      </span>
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="text-sm leading-[21px] font-semibold">
          {compact ? <MarqueeText text={title} /> : title}
        </span>
        <span
          title={compact ? meta : undefined}
          className={cn('text-[13px] leading-5 text-muted-foreground', compact && 'truncate')}
        >
          {meta}
        </span>
      </span>
      <span className="flex shrink-0 items-center gap-2 text-xs leading-4 font-medium">
        {lesson.isDraft ? <Pill tone="warning">Nháp</Pill> : null}
        {state === 'done' ? (
          <span className={cn('text-success', compact && 'sr-only')}>Hoàn thành</span>
        ) : null}
        {state === 'current' && !compact ? (
          <span className="text-primary-700">
            {lesson.progressStatus === 'IN_PROGRESS' ? 'Đang học' : 'Học tiếp'}
          </span>
        ) : null}
        {state === 'locked' ? <span className={cn(compact && 'sr-only')}>Chưa mở</span> : null}
        {canOpen && state !== 'done' ? <ChevronRight aria-hidden className="size-4" /> : null}
      </span>
    </>
  )
  if (!canOpen) return <div className={row}>{content}</div>
  const openable = cn(
    row,
    'outline-none focus-visible:ring-3 focus-visible:ring-ring/50',
    state !== 'current' && (compact ? 'hover:bg-subtle' : 'hover:bg-background'),
  )
  if (onOpen) {
    return (
      <button type="button" onClick={onOpen} className={cn(openable, 'w-full text-left')}>
        {content}
      </button>
    )
  }
  return (
    <Link
      to="/learn/$slug/lessons/$lessonId"
      params={{ slug, lessonId: lesson.id }}
      onClick={onNavigate}
      aria-current={compact && state === 'current' ? 'page' : undefined}
      className={openable}
    >
      {content}
    </Link>
  )
}
