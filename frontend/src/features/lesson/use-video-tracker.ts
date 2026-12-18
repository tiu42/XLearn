import { useEffect, useEffectEvent, useRef, useState } from 'react'

import { enqueue, queued, type Span } from '@/lib/offline-queue'
import { furthest, mergeSpans } from '@/features/player/spans'

import type { Lesson } from './api'
import { syncProgress } from './progress-sync'

type Video = NonNullable<Lesson['video']>

/** How often what was played is put in the queue, which survives closing the tab. */
const SAVE_EVERY_MS = 5_000
/** How often it goes to the server; also on pause, seek, end and when the tab is hidden. */
const SEND_EVERY_MS = 30_000
/** Closer than this to the end, the video starts over. */
const END_MARGIN_MS = 1_000

/**
 * UC-05 steps 3 and 8, 3b: starts where the learner stopped, saves what they play, and
 * learns from the server when 90 % has been played. Parts are kept until the page closes
 * and sent again each time: the server counts a part once.
 */
export function useVideoTracker({
  userId,
  lesson,
  video,
}: {
  userId: string
  lesson: Lesson
  video: Video
}) {
  const lessonId = lesson.id
  const [start] = useState(() => {
    const waiting = queued(userId, lessonId)?.video
    const played = mergeSpans(waiting?.played ?? [])
    const completed = lesson.progressStatus === 'COMPLETED'
    const reachMs = Math.max(video.maxPositionMs, furthest(played))
    let position = waiting?.position ?? lesson.resumePositionMs ?? 0
    if (position >= video.durationMs - END_MARGIN_MS) position = 0
    if (!completed && !video.allowSeekForward) position = Math.min(position, reachMs)
    return { played, completed, reachMs, position }
  })
  const [completed, setCompleted] = useState(start.completed)
  const state = useRef({
    played: start.played,
    position: start.position,
    dirty: false,
    completed: start.completed,
  })

  function save() {
    const s = state.current
    if (!s.dirty) return
    s.dirty = false
    enqueue(userId, lessonId, {
      video: { position: s.position, played: s.played, wasCompleted: s.completed },
    })
  }

  async function send() {
    save()
    const statuses = await syncProgress(userId)
    if (statuses.get(lessonId) === 'COMPLETED' && !state.current.completed) {
      state.current.completed = true
      setCompleted(true)
    }
  }

  function onPlayed(fromMs: number, toMs: number) {
    const s = state.current
    s.played = mergeSpans([...s.played, [fromMs, toMs] as Span])
    s.position = toMs
    s.dirty = true
  }

  function onStop(positionMs: number) {
    state.current.position = positionMs
    state.current.dirty = true
    void send()
  }

  const onTimer = useEffectEvent((then: 'save' | 'send') => {
    if (then === 'save') save()
    else void send()
  })

  useEffect(() => {
    enqueue(userId, lessonId, { open: true })
    void syncProgress(userId)
    const saver = window.setInterval(() => onTimer('save'), SAVE_EVERY_MS)
    const sender = window.setInterval(() => onTimer('send'), SEND_EVERY_MS)
    const onHide = () => {
      if (document.visibilityState === 'hidden') onTimer('send')
    }
    // Closing the tab may not leave time for a request; the queue keeps it until next time.
    const onLeave = () => onTimer('save')
    document.addEventListener('visibilitychange', onHide)
    window.addEventListener('pagehide', onLeave)
    return () => {
      window.clearInterval(saver)
      window.clearInterval(sender)
      document.removeEventListener('visibilitychange', onHide)
      window.removeEventListener('pagehide', onLeave)
      onTimer('send')
    }
  }, [userId, lessonId])

  return {
    completed,
    startMs: start.position,
    reachMs: start.reachMs,
    canSeekAhead: video.allowSeekForward || completed,
    onPlayed,
    onStop,
    /** Sends what has been played; an in-video question needs the server to know. */
    sync: send,
  }
}
