import { Link } from '@tanstack/react-router'

const TAB =
  'inline-flex h-9 items-center rounded-lg px-3 text-sm font-medium text-muted-foreground outline-none focus-visible:ring-3 focus-visible:ring-ring/50 aria-[current=page]:bg-surface aria-[current=page]:font-semibold aria-[current=page]:text-foreground aria-[current=page]:shadow-sm'

/** "Thêm từng người" · "Nhập từ Excel" (Figma 353:20295). */
export function UserTabs() {
  return (
    <nav aria-label="Cách thêm người dùng" className="mb-5 inline-flex gap-1 rounded-xl bg-muted p-1">
      <Link to="/admin/users/new" className={TAB}>
        Thêm từng người
      </Link>
      <Link to="/admin/users/import" className={TAB}>
        Nhập từ Excel
      </Link>
    </nav>
  )
}
