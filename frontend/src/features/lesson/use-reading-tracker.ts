import { useEffect, useLayoutEffect, useState, type RefObject } from 'react'

import { enqueue, queued } from '@/lib/offline-queue'

import type { Lesson } from './api'
import { syncProgress } from './progress-sync'

const MIN_READING_MS = 5_000
const SEND_EVERY_MS = 10_000
/** Just below the sticky header: the first block still visible here is being read. */
const READING_LINE_PX = 85

const blocksOf = (article: HTMLElement) =>
  article.querySelectorAll<HTMLElement>(':scope > [data-block]')

function blockAtReadingLine(article: HTMLElement): number {
  const blocks = [...blocksOf(article)]
  const index = blocks.findIndex((b) => b.getBoundingClientRect().bottom > READING_LINE_PX)
  return index === -1 ? Math.max(0, blocks.length - 1) : index
}

/**
 * UC-06 steps 3 and 5 for a text lesson: goes back to where the learner stopped, saves the
 * position, and finishes the lesson once it has been open for 5 seconds (while the tab is
 * visible) and its end has been seen, whichever comes last. Returns whether it is finished.
 */
export function useReadingTracker({
  userId,
  lesson,
  articleRef,
  endRef,
}: {
  userId: string
  lesson: Lesson
  articleRef: RefObject<HTMLElement | null>
  endRef: RefObject<HTMLElement | null>
}): boolean {
  const lessonId = lesson.id
  // As it was on arrival: what is saved from here on must not move the page.
  const [start] = useState(() => {
    const waiting = queued(userId, lessonId)
    const completed = lesson.progressStatus === 'COMPLETED' || waiting?.end === true
    return { completed, block: completed ? 0 : (waiting?.block ?? lesson.resumeBlockIndex ?? 0) }
  })
  const [completed, setCompleted] = useState(start.completed)

  useLayoutEffect(() => {
    if (!articleRef.current || start.block === 0) return
    blocksOf(articleRef.current)[start.block]?.scrollIntoView({ behavior: 'instant' })
  }, [articleRef, start])

  useEffect(() => {
    enqueue(userId, lessonId, { open: true })
    void syncProgress(userId)
  }, [userId, lessonId])

  useEffect(() => {
    const article = articleRef.current
    const end = endRef.current
    if (start.completed || !article || !end) return

    let finished = false
    let seenEnd = false
    let readMs = 0
    let lastTick = performance.now()
    let lastBlock = start.block
    let scrollTimer: number | undefined

    function finishIfRead() {
      if (finished || !seenEnd || readMs < MIN_READING_MS) return
      finished = true
      setCompleted(true)
      enqueue(userId, lessonId, { end: true })
      void syncProgress(userId)
    }

    const savePosition = () => {
      window.clearTimeout(scrollTimer)
      scrollTimer = undefined
      const block = blockAtReadingLine(article)
      if (block === lastBlock) return
      lastBlock = block
      enqueue(userId, lessonId, { block })
    }

    const observer = new IntersectionObserver(([entry]) => {
      // Above the screen counts too: a fast scroll can jump past it.
      if (!entry.isIntersecting && entry.boundingClientRect.top > 0) return
      seenEnd = true
      finishIfRead()
    })
    observer.observe(end)

    const ticker = window.setInterval(() => {
      const now = performance.now()
      // Capped: a laptop that slept did not read.
      if (document.visibilityState === 'visible') readMs += Math.min(now - lastTick, 1_000)
      lastTick = now
      finishIfRead()
    }, 250)
    const sender = window.setInterval(() => void syncProgress(userId), SEND_EVERY_MS)

    const onScroll = () => {
      scrollTimer ??= window.setTimeout(savePosition, 500)
    }
    const onHide = () => {
      if (document.visibilityState !== 'hidden') return
      if (scrollTimer !== undefined) savePosition()
      void syncProgress(userId)
    }
    window.addEventListener('scroll', onScroll, { passive: true })
    document.addEventListener('visibilitychange', onHide)

    return () => {
      observer.disconnect()
      window.clearInterval(ticker)
      window.clearInterval(sender)
      // Not savePosition(): the article may already be off the page.
      window.clearTimeout(scrollTimer)
      window.removeEventListener('scroll', onScroll)
      document.removeEventListener('visibilitychange', onHide)
      void syncProgress(userId)
    }
  }, [userId, lessonId, start, articleRef, endRef])

  return completed
}
