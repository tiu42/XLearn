import { useState } from 'react'
import type { FieldErrors } from 'react-hook-form'

import { errorMessage } from '@/lib/problem'

import type { CourseValues } from './form'

export type SaveFailure = { id: number; messages: string[] }

/** What the toast says after a save that did not go through. */
export function useSaveFailure() {
  const [failure, setFailure] = useState<SaveFailure | null>(null)
  const show = (messages: string[]) =>
    setFailure((previous) => ({ id: (previous?.id ?? 0) + 1, messages }))
  return {
    failure,
    clear: () => setFailure(null),
    /** Fields refused by the form; it also moves to the first of them. */
    showInvalid: (errors: FieldErrors<CourseValues>) =>
      show(Object.values(errors).flatMap((error) => error?.message?.toString() ?? [])),
    /** Refused by the server, or never reached it. */
    showError: (error: Error) => show([errorMessage(error)]),
  }
}
