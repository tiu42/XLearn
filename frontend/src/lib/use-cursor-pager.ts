import { useState } from 'react'

export type CursorPager = {
  page: number
  /** Cursor of the current page; undefined on the first one. */
  cursor: string | undefined
  next: (cursor: string) => void
  previous: () => void
}

/**
 * Previous/next over a cursor-paginated list (8.1): the API only gives the next cursor,
 * so the ones already used are kept here. Back to page 1 when `resetKey` (the filters)
 * changes, and after a page reload.
 */
export function useCursorPager(resetKey: string): CursorPager {
  const [key, setKey] = useState(resetKey)
  const [cursors, setCursors] = useState<string[]>([])
  if (key !== resetKey) {
    setKey(resetKey)
    setCursors([])
  }
  return {
    page: cursors.length + 1,
    cursor: cursors.at(-1),
    next: (cursor) => setCursors([...cursors, cursor]),
    previous: () => setCursors(cursors.slice(0, -1)),
  }
}
