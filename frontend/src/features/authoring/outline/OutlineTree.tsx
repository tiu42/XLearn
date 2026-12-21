import { useState, type ReactNode } from 'react'
import {
  closestCenter,
  DndContext,
  DragOverlay,
  PointerSensor,
  pointerWithin,
  useSensor,
  useSensors,
  type CollisionDetection,
  type DragEndEvent,
  type DragOverEvent,
} from '@dnd-kit/core'
import { SortableContext, useSortable, verticalListSortingStrategy } from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { Link } from '@tanstack/react-router'
import {
  ArrowDown,
  ArrowUp,
  ChevronRight,
  Ellipsis,
  GripVertical,
  Pencil,
  Plus,
  Trash2,
} from 'lucide-react'

import { Pill } from '@/components/app/course/Pill'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { cn } from '@/lib/utils'

import type { LessonType, Outline, OutlineLesson, OutlineModule } from './api'
import { LESSON_TYPES, lessonNumbers, lessonSummary, lessonTag } from './format'
import {
  arrange,
  moveModule,
  orderOf,
  placeLesson,
  sameOrder,
  stepLesson,
  type Order,
} from './order'

export type OutlineActions = {
  onReorder: (order: Order) => void
  onAddLesson: (module: OutlineModule, type: LessonType) => void
  onRename: (module: OutlineModule) => void
  onDeleteModule: (module: OutlineModule) => void
  onDeleteLesson: (lesson: OutlineLesson) => void
}

const ITEM = 'gap-2.5 px-2.5 py-2'

const kindOf = (item: { data: { current?: Record<string, unknown> } }) => item.data.current?.kind

/** A chapter goes over chapters; a lesson over lessons, else over the chapter under the pointer. */
const collisions: CollisionDetection = (args) => {
  const over = (kind: string) => ({
    ...args,
    droppableContainers: args.droppableContainers.filter((c) => kindOf(c) === kind),
  })
  const same = pointerWithin(over(String(kindOf(args.active))))
  if (same.length) return same
  return kindOf(args.active) === 'module'
    ? closestCenter(over('module'))
    : pointerWithin(over('module'))
}

const SILENT = { onDragStart: silent, onDragOver: silent, onDragEnd: silent, onDragCancel: silent }
function silent() {
  return undefined
}

/**
 * The chapters and lessons (Figma 335:14410). Dragged by their handles; the "⋯" menus move them
 * too, for the keyboard and for those who cannot drag.
 */
export function OutlineTree({ outline, actions }: { outline: Outline; actions: OutlineActions }) {
  /** While dragging; the saved order otherwise. */
  const [draft, setDraft] = useState<Order | null>(null)
  const [activeId, setActiveId] = useState<string | null>(null)
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 4 } }))
  const saved = orderOf(outline)
  const order = draft ?? saved
  const shown = draft ? arrange(outline, draft) : outline
  const numbers = lessonNumbers(shown)

  function stop() {
    setDraft(null)
    setActiveId(null)
  }

  function save(next: Order) {
    if (!sameOrder(next, saved)) actions.onReorder(next)
  }

  /** Into another chapter as soon as the pointer is there, so that it makes room. */
  function onDragOver({ active, over }: DragOverEvent) {
    if (!over || kindOf(active) !== 'lesson') return
    const id = String(active.id)
    const overId = String(over.id)
    const from = order.find((m) => m.lessonIds.includes(id))
    const to = order.find((m) => m.id === overId || m.lessonIds.includes(overId))
    if (!from || !to || from === to) return
    // -1 on the chapter itself: its name or its empty box.
    setDraft(placeLesson(order, id, to.id, Math.max(0, to.lessonIds.indexOf(overId))))
  }

  function onDragEnd({ active, over }: DragEndEvent) {
    const id = String(active.id)
    const overId = over ? String(over.id) : id
    let next = order
    if (overId !== id) {
      if (kindOf(active) === 'module') {
        next = moveModule(
          order,
          id,
          order.findIndex((m) => m.id === overId),
        )
      } else {
        const to = order.find((m) => m.lessonIds.includes(overId))
        if (to) next = placeLesson(order, id, to.id, to.lessonIds.indexOf(overId))
      }
    }
    save(next)
    stop()
  }

  const dragged =
    shown.modules.find((m) => m.id === activeId) ??
    shown.modules.flatMap((m) => m.lessons).find((l) => l.id === activeId)

  return (
    <DndContext
      sensors={sensors}
      collisionDetection={collisions}
      onDragStart={({ active }) => {
        setActiveId(String(active.id))
        setDraft(saved)
      }}
      onDragOver={onDragOver}
      onDragEnd={onDragEnd}
      onDragCancel={stop}
      accessibility={{ announcements: SILENT }}
    >
      <SortableContext items={order.map((m) => m.id)} strategy={verticalListSortingStrategy}>
        <ol className="flex flex-col gap-3">
          {shown.modules.map((module, i) => (
            <ModuleBox
              key={module.id}
              module={module}
              number={i + 1}
              last={i === shown.modules.length - 1}
              actions={actions}
              onMove={(step) => save(moveModule(order, module.id, i + step))}
            >
              <SortableContext items={module.lessons} strategy={verticalListSortingStrategy}>
                {module.lessons.map((lesson) => (
                  <LessonRow
                    key={lesson.id}
                    lesson={lesson}
                    outline={outline}
                    numbers={numbers}
                    up={stepLesson(order, lesson.id, -1)}
                    down={stepLesson(order, lesson.id, 1)}
                    onMove={save}
                    onDelete={() => actions.onDeleteLesson(lesson)}
                  />
                ))}
              </SortableContext>
            </ModuleBox>
          ))}
        </ol>
      </SortableContext>
      <DragOverlay>
        {dragged ? (
          <div className="flex h-14 items-center gap-3 rounded-xl border bg-surface px-4 text-sm font-semibold shadow-[0_8px_32px_0_rgb(0_0_0/0.18)]">
            <GripVertical aria-hidden className="size-4 shrink-0 text-muted-foreground" />
            <span className="truncate">{dragged.title}</span>
          </div>
        ) : null}
      </DragOverlay>
    </DndContext>
  )
}

function useSortableItem(id: string, kind: 'module' | 'lesson') {
  const { setNodeRef, setActivatorNodeRef, listeners, transform, transition, isDragging } =
    useSortable({ id, data: { kind } })
  return {
    item: {
      ref: setNodeRef,
      style: { transform: CSS.Translate.toString(transform), transition },
    },
    dragging: isDragging,
    // For the mouse and touch only: the menu does the same from the keyboard.
    handle: (
      <span
        ref={setActivatorNodeRef}
        {...listeners}
        aria-hidden
        title="Kéo để sắp xếp"
        className="relative z-10 -m-2 flex shrink-0 cursor-grab touch-none p-2 text-muted-foreground active:cursor-grabbing"
      >
        <GripVertical className="size-4" />
      </span>
    ),
  }
}

function MoreMenu({ label, children }: { label: string; children: ReactNode }) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon-lg" className="relative z-10" aria-label={label}>
          <Ellipsis className="size-5" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-52">
        {children}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

function MoveItems({ onUp, onDown }: { onUp?: () => void; onDown?: () => void }) {
  return (
    <>
      <DropdownMenuItem className={ITEM} disabled={!onUp} onSelect={onUp}>
        <ArrowUp />
        Chuyển lên
      </DropdownMenuItem>
      <DropdownMenuItem className={ITEM} disabled={!onDown} onSelect={onDown}>
        <ArrowDown />
        Chuyển xuống
      </DropdownMenuItem>
    </>
  )
}

function ModuleBox({
  module,
  number,
  last,
  actions,
  onMove,
  children,
}: {
  module: OutlineModule
  number: number
  last: boolean
  actions: OutlineActions
  onMove: (step: -1 | 1) => void
  children: ReactNode
}) {
  const { item, handle, dragging } = useSortableItem(module.id, 'module')
  return (
    <li
      {...item}
      className={cn('overflow-hidden rounded-xl border bg-surface', dragging && 'opacity-40')}
    >
      <div className="flex min-h-[66px] items-center gap-3 bg-subtle py-2 pr-3 pl-4">
        {handle}
        <div className="min-w-0 flex-1">
          <p className="text-xs leading-4 font-semibold text-primary-700 uppercase">
            Chương {number}
          </p>
          <h3 className="text-base leading-6 font-semibold break-words">{module.title}</h3>
        </div>
        <span className="shrink-0 text-[13px] text-muted-foreground">
          {module.lessons.length} bài
        </span>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button
              variant="ghost"
              size="lg"
              className="font-semibold text-text-secondary"
              aria-label={`Thêm bài học vào chương ${number}`}
            >
              <Plus aria-hidden />
              Bài học
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-[300px] p-2">
            {(Object.keys(LESSON_TYPES) as LessonType[]).map((type) => {
              const { label, hint, Icon } = LESSON_TYPES[type]
              return (
                <DropdownMenuItem
                  key={type}
                  className="gap-3 px-2.5 py-2"
                  onSelect={() => actions.onAddLesson(module, type)}
                >
                  <Icon className="size-[18px]" />
                  <span className="flex flex-col">
                    <span className="text-sm leading-[21px] font-semibold">{label}</span>
                    <span className="text-[13px] leading-5 text-muted-foreground">{hint}</span>
                  </span>
                </DropdownMenuItem>
              )
            })}
          </DropdownMenuContent>
        </DropdownMenu>
        <MoreMenu label={`Thao tác với chương ${module.title}`}>
          <DropdownMenuItem className={ITEM} onSelect={() => actions.onRename(module)}>
            <Pencil />
            Đổi tên
          </DropdownMenuItem>
          <MoveItems
            onUp={number > 1 ? () => onMove(-1) : undefined}
            onDown={last ? undefined : () => onMove(1)}
          />
          <DropdownMenuItem
            variant="destructive"
            className={ITEM}
            onSelect={() => actions.onDeleteModule(module)}
          >
            <Trash2 />
            Xóa chương
          </DropdownMenuItem>
        </MoreMenu>
      </div>
      {module.lessons.length ? (
        <ol>{children}</ol>
      ) : (
        <p className="border-t px-4 py-5 text-center text-[13px] leading-5 text-muted-foreground">
          Chương chưa có bài học.
        </p>
      )}
    </li>
  )
}

function LessonRow({
  lesson,
  outline,
  numbers,
  up,
  down,
  onMove,
  onDelete,
}: {
  lesson: OutlineLesson
  outline: Outline
  numbers: Map<string, string>
  /** The order after one step; null at the ends of the course. */
  up: Order | null
  down: Order | null
  onMove: (order: Order) => void
  onDelete: () => void
}) {
  const { item, handle, dragging } = useSortableItem(lesson.id, 'lesson')
  const { Icon } = LESSON_TYPES[lesson.type]
  const tag = lessonTag(lesson, outline.courseStatus)
  const needed = lesson.prerequisiteLessonId && numbers.get(lesson.prerequisiteLessonId)
  return (
    <li
      {...item}
      className={cn(
        'relative flex min-h-[66px] items-center gap-3 border-t bg-surface py-2 pr-3 pl-4 hover:bg-background',
        dragging && 'opacity-40',
      )}
    >
      {handle}
      <Icon aria-hidden className="size-[18px] shrink-0 text-text-secondary" />
      <div className="min-w-0 flex-1">
        <Link
          to="/teach/lessons/$lessonId/edit"
          params={{ lessonId: lesson.id }}
          // The whole row, under the handle and the menu.
          className="text-sm leading-[21px] font-semibold break-words outline-none after:absolute after:inset-0 focus-visible:after:ring-3 focus-visible:after:ring-ring/50 focus-visible:after:ring-inset"
        >
          {numbers.get(lesson.id)} {lesson.title}
        </Link>
        <p className="text-[13px] leading-5 text-muted-foreground">{lessonSummary(lesson)}</p>
      </div>
      <div className="flex shrink-0 items-center gap-3 max-md:hidden">
        {needed ? (
          <span className="text-[13px] text-muted-foreground">Sau bài {needed}</span>
        ) : null}
        <Pill tone={lesson.isRequired ? 'brand' : 'neutral'}>
          {lesson.isRequired ? 'Bắt buộc' : 'Tùy chọn'}
        </Pill>
        <Pill tone={tag.tone}>{tag.label}</Pill>
      </div>
      <ChevronRight aria-hidden className="size-4 shrink-0 text-muted-foreground" />
      <MoreMenu label={`Thao tác với bài ${lesson.title}`}>
        <MoveItems
          onUp={up ? () => onMove(up) : undefined}
          onDown={down ? () => onMove(down) : undefined}
        />
        <DropdownMenuItem variant="destructive" className={ITEM} onSelect={onDelete}>
          <Trash2 />
          {lesson.hasLearners ? 'Lưu trữ' : 'Xóa'}
        </DropdownMenuItem>
      </MoreMenu>
    </li>
  )
}
