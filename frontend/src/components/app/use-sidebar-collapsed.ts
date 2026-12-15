import { useState, useSyncExternalStore } from 'react'

const NARROW = '(max-width: 1023px)'

function subscribe(onChange: () => void) {
  const query = window.matchMedia(NARROW)
  query.addEventListener('change', onChange)
  return () => query.removeEventListener('change', onChange)
}

/** The choice is kept per user in this browser; below 1024 px it starts collapsed (4.5). */
export function useSidebarCollapsed(userId: string) {
  const key = `xl_sidebar_collapsed:${userId}`
  const narrow = useSyncExternalStore(subscribe, () => window.matchMedia(NARROW).matches)
  const [wideCollapsed, setWideCollapsed] = useState(() => localStorage.getItem(key) === '1')
  const [narrowCollapsed, setNarrowCollapsed] = useState(true)

  function setCollapsed(next: boolean) {
    if (narrow) {
      setNarrowCollapsed(next)
      return
    }
    setWideCollapsed(next)
    localStorage.setItem(key, next ? '1' : '0')
  }

  return [narrow ? narrowCollapsed : wideCollapsed, setCollapsed] as const
}
