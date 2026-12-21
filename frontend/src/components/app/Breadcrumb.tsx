import type { ReactNode } from 'react'
import { ChevronRight } from 'lucide-react'

/** Links to the pages above, then the current page. */
export function Breadcrumb({
  parent,
  current,
}: {
  parent: ReactNode | ReactNode[]
  current: string
}) {
  const parents: ReactNode[] = Array.isArray(parent) ? parent : [parent]
  return (
    <nav aria-label="Đường dẫn" className="mb-6">
      <ol className="flex flex-wrap items-center gap-2 text-[13px] leading-5 text-muted-foreground">
        {parents.map((link, i) => (
          <li key={i} className="flex items-center gap-2 [&_a]:rounded-sm [&_a]:outline-none [&_a]:hover:text-foreground [&_a]:focus-visible:ring-3 [&_a]:focus-visible:ring-ring/50">
            {link}
            <ChevronRight aria-hidden className="size-3.5" />
          </li>
        ))}
        <li aria-current="page" className="text-foreground">
          {current}
        </li>
      </ol>
    </nav>
  )
}
