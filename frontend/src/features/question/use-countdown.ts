import { useEffect, useEffectEvent, useRef, useState } from 'react'

/**
 * Time left until a deadline set by the server (8.1): the device clock may be wrong, so the
 * countdown runs on the gap between the server's time and the device's when the data came.
 * Calls onEnd once when it reaches 0. Null when there is no deadline.
 */
export function useCountdown(
  deadlineAt: string | null | undefined,
  serverNow: string,
  receivedAt: number,
  onEnd?: () => void,
): number | null {
  const skew = Date.parse(serverNow) - receivedAt
  const end = deadlineAt ? Date.parse(deadlineAt) : null
  const left = () => (end === null ? null : Math.max(0, end - (Date.now() + skew)))
  const [remaining, setRemaining] = useState(left)
  const ended = useRef(false)
  const fireEnd = useEffectEvent(() => onEnd?.())

  useEffect(() => {
    if (end === null) return
    const tick = () => {
      const ms = Math.max(0, end - (Date.now() + skew))
      setRemaining(ms)
      if (ms === 0 && !ended.current) {
        ended.current = true
        fireEnd()
      }
    }
    tick()
    const timer = setInterval(tick, 1000)
    return () => clearInterval(timer)
  }, [end, skew])

  return remaining
}

/** Countdown: "14:32", "1:05:09". */
export function formatRemaining(ms: number): string {
  const total = Math.max(0, Math.ceil(ms / 1000))
  const h = Math.floor(total / 3600)
  const mm = String(Math.floor((total % 3600) / 60)).padStart(2, '0')
  const ss = String(total % 60).padStart(2, '0')
  return h ? `${h}:${mm}:${ss}` : `${mm}:${ss}`
}
