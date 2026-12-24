import { DropdownMenuItem } from '@/components/ui/dropdown-menu'

/** One way to add a question, in the menu of "Thêm câu". */
export function AddChoice({
  title,
  description,
  onSelect,
}: {
  title: string
  description: string
  onSelect: () => void
}) {
  return (
    <DropdownMenuItem className="flex-col items-start gap-0 px-3 py-2" onSelect={onSelect}>
      <span className="text-sm font-semibold">{title}</span>
      <span className="text-[13px] text-muted-foreground">{description}</span>
    </DropdownMenuItem>
  )
}
