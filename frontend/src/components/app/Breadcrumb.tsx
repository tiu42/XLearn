import type { ReactNode } from 'react'
import { ChevronRight } from 'lucide-react'

/** A link to the page above, then the current page. */
export function Breadcrumb({ parent, current }: { parent: ReactNode; current: string }) {
  return (
    <nav aria-label="Đường dẫn" className="mb-6">
      <ol className="flex flex-wrap items-center gap-2 text-[13px] leading-5 text-muted-foreground">
        <li className="flex items-center gap-2 [&_a]:rounded-sm [&_a]:outline-none [&_a]:hover:text-foreground [&_a]:focus-visible:ring-3 [&_a]:focus-visible:ring-ring/50">
          {parent}
          <ChevronRight aria-hidden className="size-3.5" />
        </li>
        <li aria-current="page" className="text-foreground">
          {current}
        </li>
      </ol>
    </nav>
  )
}
