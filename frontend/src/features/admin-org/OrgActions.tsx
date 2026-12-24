import { CircleSlash, Ellipsis, Pencil, RotateCcw } from 'lucide-react'

import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'

const ITEM = 'gap-2.5 px-2.5 py-2'

/** "⋯" of a department or a job title: edit, stop using or use again. */
export function OrgActions({
  name,
  isActive,
  kept,
  busy,
  onEdit,
  onToggle,
}: {
  name: string
  isActive: boolean
  /** Why it cannot be stopped now, in a few words. */
  kept?: string
  busy: boolean
  onEdit: () => void
  onToggle: () => void
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="icon-lg"
          aria-label={`Thao tác với ${name}`}
          // Above the button that covers the row.
          className="relative z-10"
        >
          <Ellipsis className="size-5" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-64">
        <DropdownMenuItem className={ITEM} onSelect={onEdit}>
          <Pencil />
          Sửa
        </DropdownMenuItem>
        {isActive ? (
          <DropdownMenuItem
            className={ITEM}
            disabled={busy || kept !== undefined}
            onSelect={onToggle}
          >
            <CircleSlash />
            {kept ? `Ngưng dùng (${kept})` : 'Ngưng dùng'}
          </DropdownMenuItem>
        ) : (
          <DropdownMenuItem className={ITEM} disabled={busy} onSelect={onToggle}>
            <RotateCcw />
            Dùng lại
          </DropdownMenuItem>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
