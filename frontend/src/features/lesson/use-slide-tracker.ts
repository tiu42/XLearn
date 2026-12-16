import { useEffect, useEffectEvent, useRef, useState } from 'react'

import { enqueue, queued } from '@/lib/offline-queue'

import type { Lesson } from './api'
import { SEND_EVERY_MS, syncProgress } from './progress-sync'
import { afterReading } from './reading-time'

/**
 * UC-06 steps 3 and 5 for a slide lesson: starts at the slide the learner stopped at, saves
 * the one being viewed, and finishes the lesson once it has been open for 5 seconds (while
 * the tab is visible) and its last slide has been reached, whichever comes last.
 */
export function useSlideTracker({
  userId,
  lesson,
  slideCount,
}: {
  userId: string
  lesson: Lesson
  slideCount: number
}) {
  const lessonId = lesson.id
  const [start] = useState(() => {
    const waiting = queued(userId, lessonId)
    const completed = lesson.progressStatus === 'COMPLETED' || waiting?.lastSlide !== undefined
    const slide = completed ? 1 : (waiting?.slide ?? lesson.resumeSlideNo ?? 1)
    return { completed, slide: Math.min(slide, slideCount) }
  })
  const [slideNo, setSlideNo] = useState(start.slide)
  const [completed, setCompleted] = useState(start.completed)
  const progress = useRef({ readEnough: false, seenLast: false, finished: start.completed })

  useEffect(() => {
    enqueue(userId, lessonId, { open: true })
    void syncProgress(userId)
  }, [userId, lessonId])

  function finishIfSeen() {
    const p = progress.current
    if (p.finished || !p.readEnough || !p.seenLast) return
    p.finished = true
    setCompleted(true)
    enqueue(userId, lessonId, { lastSlide: slideCount })
    void syncProgress(userId)
  }

  const onSlideShown = useEffectEvent((shown: number) => {
    if (progress.current.finished) return
    if (shown === slideCount) {
      // Not saved as a position: the server would take it as finished.
      progress.current.seenLast = true
      finishIfSeen()
    } else {
      enqueue(userId, lessonId, { slide: shown })
    }
  })
  useEffect(() => onSlideShown(slideNo), [slideNo])

  const onReadEnough = useEffectEvent(() => {
    progress.current.readEnough = true
    finishIfSeen()
  })
  useEffect(() => {
    if (start.completed) return
    const stopWaiting = afterReading(() => onReadEnough())
    const sender = window.setInterval(() => void syncProgress(userId), SEND_EVERY_MS)
    const onHide = () => {
      if (document.visibilityState === 'hidden') void syncProgress(userId)
    }
    document.addEventListener('visibilitychange', onHide)
    return () => {
      stopWaiting()
      window.clearInterval(sender)
      document.removeEventListener('visibilitychange', onHide)
      void syncProgress(userId)
    }
  }, [userId, start])

  return { slideNo, setSlideNo, completed }
}
