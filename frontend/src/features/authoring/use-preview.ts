import { useId, useState } from 'react'
import { flushSync } from 'react-dom'

/** Opens and closes the preview over a form. */
export function usePreview() {
  const [isOpen, setIsOpen] = useState(false)
  const buttonId = useId()
  return {
    isOpen,
    buttonId,
    open: () => setIsOpen(true),
    /** Back to where the user was in the form. */
    back: () => {
      setIsOpen(false)
      setTimeout(() => document.getElementById(buttonId)?.focus({ preventScroll: true }))
    },
    /** Gone at once, so that a wrong field under it can take the focus. */
    close: () => flushSync(() => setIsOpen(false)),
  }
}
