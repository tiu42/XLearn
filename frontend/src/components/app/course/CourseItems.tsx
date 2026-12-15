import type { ReactNode } from 'react'
import { Link } from '@tanstack/react-router'
import { ArrowRight } from 'lucide-react'

import coverPlaceholder from '@/assets/course/cover-placeholder.png'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

import type { DueState } from './format'
import { Pill } from './Pill'
import type { CourseView } from './view'

export type CourseMeta = { icon: ReactNode; text: string }

/** What a card (grid) and a row (list) show; each page maps its API rows to this. */
export type CourseItem = {
  id: string
  slug: string
  title: string
  coverUrl: string | null
  /** Level, then how the learner joined. */
  tags: { label: string; tone?: 'neutral' | 'brand' }[]
  dueState: DueState
  /** Shown in the list only. */
  summary?: string | null
  gridMeta: ReactNode
  listMeta: CourseMeta[]
  /** null: not joined yet, no progress bar and no button. */
  progress: { pct: number; completed: boolean } | null
  action?: string
}

const DUE_LABEL: Record<Exclude<DueState, 'NONE'>, string> = {
  DUE_SOON: 'Sắp đến hạn',
  OVERDUE: 'Quá hạn',
}

function DuePill({ state }: { state: DueState }) {
  if (state === 'NONE') return null
  return <Pill tone={state === 'OVERDUE' ? 'danger' : 'warning'}>{DUE_LABEL[state]}</Pill>
}

function Tags({ item }: { item: CourseItem }) {
  return item.tags.map((tag) => (
    <Pill key={tag.label} tone={tag.tone}>
      {tag.label}
    </Pill>
  ))
}

function CourseProgress({ item, className }: { item: CourseItem; className?: string }) {
  if (!item.progress) return null
  const { pct, completed } = item.progress
  // Never round up to 100 % while something is left.
  const shown = pct >= 100 ? 100 : Math.min(99, Math.round(pct))
  return (
    <div className={cn('flex items-center gap-2.5', className)}>
      <div
        role="progressbar"
        aria-label={`Tiến độ khóa ${item.title}`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={shown}
        className="h-1.5 min-w-0 flex-1 overflow-hidden rounded-full bg-subtle"
      >
        <div
          className={cn(
            'h-full rounded-full',
            completed ? 'bg-success' : item.dueState === 'NONE' ? 'bg-primary' : 'bg-warning',
          )}
          style={{ width: `${pct}%` }}
        />
      </div>
      <span className="w-10 text-right text-[13px] leading-5 font-semibold">{shown}%</span>
    </div>
  )
}

function Cover({ item, className }: { item: CourseItem; className?: string }) {
  return (
    <img
      src={item.coverUrl ?? coverPlaceholder}
      alt=""
      className={cn('object-cover', className)}
    />
  )
}

/** Covers the card, so the whole card opens the course with one link in the tab order. */
function TitleLink({ item }: { item: CourseItem }) {
  return (
    <Link
      to="/courses/$slug"
      params={{ slug: item.slug }}
      className="outline-none after:absolute after:inset-0 after:rounded-2xl focus-visible:after:ring-3 focus-visible:after:ring-ring/50"
    >
      {item.title}
    </Link>
  )
}

/** Figma 318:17247. */
function CourseCard({ item }: { item: CourseItem }) {
  return (
    <li className="relative flex min-h-[319px] flex-col overflow-hidden rounded-2xl border bg-card transition-shadow hover:shadow-md">
      <Cover item={item} className="h-[136px] w-full" />
      {item.dueState !== 'NONE' ? (
        <div className="absolute top-3 right-3">
          <DuePill state={item.dueState} />
        </div>
      ) : null}
      <div className="flex flex-1 flex-col gap-2 p-4">
        <div className="flex flex-wrap gap-1.5">
          <Tags item={item} />
        </div>
        <h2 className="line-clamp-2 text-base leading-6 font-semibold">
          <TitleLink item={item} />
        </h2>
        <div className="text-[13px] leading-5 text-muted-foreground">{item.gridMeta}</div>
        <CourseProgress item={item} className="mt-auto pt-1" />
      </div>
    </li>
  )
}

/** Figma 318:16627. */
function CourseRow({ item }: { item: CourseItem }) {
  return (
    <li className="relative flex min-h-[147px] items-center gap-6 rounded-2xl border bg-card p-4 transition-shadow hover:shadow-md">
      <Cover item={item} className="hidden h-[100px] w-40 shrink-0 rounded-xl sm:block" />
      <div className="flex min-w-0 flex-1 flex-col gap-2">
        <div className="flex flex-wrap gap-1.5">
          <Tags item={item} />
          <DuePill state={item.dueState} />
        </div>
        <h2 className="text-base leading-6 font-semibold">
          <TitleLink item={item} />
        </h2>
        {item.summary ? (
          <p className="line-clamp-1 text-sm leading-[21px] text-text-secondary">{item.summary}</p>
        ) : null}
        <MetaList items={item.listMeta} />
        <CourseProgress item={item} className="max-w-[520px]" />
      </div>
      {item.action ? (
        // Above the link that covers the row. The title already is that link for keyboards.
        <Button asChild size="s" className="relative shrink-0">
          <Link to="/courses/$slug" params={{ slug: item.slug }} tabIndex={-1} aria-hidden>
            {item.action}
            <ArrowRight />
          </Link>
        </Button>
      ) : null}
    </li>
  )
}

export function MetaList({ items }: { items: CourseMeta[] }) {
  return (
    <ul className="flex flex-wrap gap-x-[18px] gap-y-1 text-[13px] leading-5 text-text-secondary [&_svg]:size-[15px] [&_svg]:shrink-0">
      {items.map((meta) => (
        <li key={meta.text} className="flex items-center gap-1.5">
          {meta.icon}
          {meta.text}
        </li>
      ))}
    </ul>
  )
}

const LAYOUT: Record<CourseView, string> = {
  // At most 4 columns (Figma), also with the sidebar collapsed: 60px is the three gaps.
  grid: 'grid grid-cols-[repeat(auto-fill,minmax(max(240px,calc((100%-60px)/4)),1fr))] gap-5',
  list: 'flex flex-col gap-3',
}

export function CourseItems({
  items,
  view,
  stale,
}: {
  items: CourseItem[]
  view: CourseView
  /** The previous page, kept on screen while the next one loads. */
  stale?: boolean
}) {
  const Item = view === 'grid' ? CourseCard : CourseRow
  return (
    <ul aria-busy={stale} className={cn(LAYOUT[view], stale && 'opacity-60 transition-opacity')}>
      {items.map((item) => (
        <Item key={item.id} item={item} />
      ))}
    </ul>
  )
}

/** 5.10: 8 cards / 4 rows, and nothing at all during the first 300 ms. */
export function CourseItemsSkeleton({ view }: { view: CourseView }) {
  return (
    <div
      role="status"
      aria-label="Đang tải danh sách khóa học"
      className={cn(LAYOUT[view], 'animate-in delay-300 fill-mode-both fade-in-0')}
    >
      {Array.from({ length: view === 'grid' ? 8 : 4 }, (_, i) => (
        <div
          key={i}
          className={cn(
            'animate-pulse rounded-2xl border bg-subtle',
            view === 'grid' ? 'h-[319px]' : 'h-[147px]',
          )}
        />
      ))}
    </div>
  )
}
