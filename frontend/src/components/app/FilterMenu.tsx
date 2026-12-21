import { ChevronDown } from 'lucide-react'

import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'

/** "Danh mục: Tất cả ⌄": one choice out of a list, or all. */
export function FilterMenu<T extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string
  /** Labels may start with "– " for each level of a tree. */
  options: { value: T; label: string }[]
  value: T | undefined
  onChange: (value: T | undefined) => void
}) {
  const current = options.find((o) => o.value === value)?.label.replace(/^(– )+/, '')
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" size="s" className="border-input bg-surface font-medium">
          <span className="max-w-56 truncate">
            {label}: {value ? (current ?? 'Đang chọn') : 'Tất cả'}
          </span>
          <ChevronDown aria-hidden className="text-muted-foreground" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="max-h-80 w-64 overflow-y-auto">
        <DropdownMenuRadioGroup
          value={value ?? ''}
          onValueChange={(next) => onChange((next || undefined) as T | undefined)}
        >
          {[{ value: '', label: 'Tất cả' }, ...options].map((option) => (
            <DropdownMenuRadioItem key={option.value} value={option.value} className="py-2 pl-2.5">
              {option.label}
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
