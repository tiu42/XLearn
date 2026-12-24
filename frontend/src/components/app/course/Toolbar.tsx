import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { LayoutGrid, List, ListFilter, Search } from 'lucide-react'

import { SegmentedControl } from '@/components/app/SegmentedControl'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { cn } from '@/lib/utils'

import type { CourseView } from './view'

const DEBOUNCE_MS = 300

/** Filter button and grid/list switch on the right; tabs or the search on the left. */
export function Toolbar({ left, children }: { left: ReactNode; children: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
      {left}
      <div className="flex flex-wrap items-center gap-3">{children}</div>
    </div>
  )
}

export function SearchBox({
  value,
  placeholder,
  className,
  onChange,
}: {
  value: string
  placeholder: string
  className?: string
  onChange: (value: string) => void
}) {
  const [draft, setDraft] = useState(value)
  // Follow the URL when it changes from elsewhere (Back, "Xóa bộ lọc").
  const [seen, setSeen] = useState(value)
  if (seen !== value) {
    setSeen(value)
    if (draft.trim() !== value) setDraft(value)
  }

  const timer = useRef<number>(undefined)
  useEffect(() => () => window.clearTimeout(timer.current), [])

  function commit(next: string, delay: number) {
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => onChange(next.trim()), delay)
  }

  return (
    <form
      role="search"
      className={cn('relative w-full sm:w-[300px]', className)}
      onSubmit={(e) => {
        e.preventDefault()
        e.stopPropagation() // in a dialog over a form, React would send that form too
        commit(draft, 0)
      }}
    >
      <Search className="pointer-events-none absolute top-1/2 left-3.5 size-[18px] -translate-y-1/2 text-muted-foreground" />
      <Input
        type="search"
        aria-label={placeholder}
        placeholder={placeholder}
        maxLength={100}
        value={draft}
        onChange={(e) => {
          setDraft(e.target.value)
          commit(e.target.value, DEBOUNCE_MS)
        }}
        className="border-border pl-[42px]"
      />
    </form>
  )
}

export function FilterButton({
  activeCount,
  onClear,
  children,
}: {
  activeCount: number
  onClear: () => void
  children: ReactNode
}) {
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button variant="outline" size="m" className="border-input bg-surface px-[18px]">
          <ListFilter className="size-[18px]" />
          Bộ lọc
          {activeCount > 0 ? (
            <span className="flex size-5 items-center justify-center rounded-full bg-primary text-xs text-primary-foreground">
              {activeCount}
              <span className="sr-only"> đang bật</span>
            </span>
          ) : null}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="max-h-(--radix-popover-content-available-height) w-[540px] max-w-[calc(100vw-2rem)] gap-4 overflow-y-auto rounded-xl p-4">
        {children}
        <Button
          variant="outline"
          size="s"
          className="bg-surface"
          disabled={activeCount === 0}
          onClick={onClear}
        >
          Xóa bộ lọc
        </Button>
      </PopoverContent>
    </Popover>
  )
}

/** One filter in the popover: a single choice, or "Tất cả". */
export function FilterGroup<T extends string | number>({
  label,
  options,
  value,
  onChange,
}: {
  label: string
  options: { value: T; label: string }[]
  value: T | undefined
  onChange: (value: T | undefined) => void
}) {
  const id = useId()
  return (
    <div role="group" aria-labelledby={id} className="flex flex-col gap-2">
      <p id={id} className="text-sm font-semibold">
        {label}
      </p>
      <div className="flex flex-wrap gap-2">
        {[{ value: undefined, label: 'Tất cả' }, ...options].map((option) => (
          <Chip
            key={option.label}
            active={value === option.value}
            onClick={() => onChange(option.value)}
          >
            {option.label}
          </Chip>
        ))}
      </div>
    </div>
  )
}

/** Figma 318:15974. */
function Chip({
  active,
  onClick,
  children,
}: {
  active: boolean
  onClick: () => void
  children: ReactNode
}) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={cn(
        'h-9 rounded-full border px-3.5 text-sm font-medium whitespace-nowrap outline-none focus-visible:ring-3 focus-visible:ring-ring/50',
        active
          ? 'border-foreground bg-foreground text-surface'
          : 'border-border bg-surface text-text-secondary hover:bg-muted',
      )}
    >
      {children}
    </button>
  )
}

const VIEWS = [
  { value: 'grid', label: 'Dạng lưới', Icon: LayoutGrid },
  { value: 'list', label: 'Dạng danh sách', Icon: List },
] as const

export function ViewSwitch({
  view,
  onChange,
}: {
  view: CourseView
  onChange: (view: CourseView) => void
}) {
  return (
    <SegmentedControl<CourseView>
      label="Kiểu hiển thị"
      options={VIEWS.map(({ value, label, Icon }) => ({
        value,
        label,
        content: <Icon className="size-[18px]" />,
        iconOnly: true,
      }))}
      value={view}
      onChange={onChange}
      itemClassName="w-9"
    />
  )
}
