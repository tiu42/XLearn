import { useEffect, useState } from 'react'

import type { CoverChange } from './api'

/** The cover chosen in the form, kept in the browser until the form is saved. */
export function useCoverDraft(savedUrl: string | null) {
  const [draft, setDraft] = useState<{ file: File; url: string } | 'removed' | null>(null)
  useEffect(
    () => () => {
      if (draft && draft !== 'removed') URL.revokeObjectURL(draft.url)
    },
    [draft],
  )
  const change: CoverChange = draft === 'removed' ? null : draft?.file
  return {
    change,
    isDirty: draft !== null,
    /** What to show now. */
    url: draft === 'removed' ? null : (draft?.url ?? savedUrl),
    pick: (file: File) => setDraft({ file, url: URL.createObjectURL(file) }),
    // Without a saved one there is nothing left to save.
    remove: () => setDraft(savedUrl ? 'removed' : null),
    reset: () => setDraft(null),
  }
}
