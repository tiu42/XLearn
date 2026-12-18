import { useSyncExternalStore } from 'react'

/** Full screen for one element: the slide viewer, the video player. */
export function useFullscreen(ref: React.RefObject<HTMLElement | null>) {
  const active = useSyncExternalStore(
    (onChange) => {
      document.addEventListener('fullscreenchange', onChange)
      return () => document.removeEventListener('fullscreenchange', onChange)
    },
    () => document.fullscreenElement !== null,
  )
  const toggle = () => {
    // The browser may refuse; the element stays usable as it is.
    if (active) void document.exitFullscreen().catch(() => {})
    else void ref.current?.requestFullscreen().catch(() => {})
  }
  // Missing on iPhone.
  return { supported: document.fullscreenEnabled === true, active, toggle }
}
