import { useRef, useState, type RefObject } from 'react'

import type { Answer } from '@/features/question/answer'
import type { PlayerHandle } from '@/features/player/VideoPlayer'
import { ApiError } from '@/lib/problem'
import { uuid7 } from '@/lib/uuid'

import {
  answerCheckpoint,
  fetchCheckpointQuestion,
  type AttemptFeedback,
  type AttemptSubmit,
  type CheckpointMarker,
  type CheckpointQuestion,
  type CheckpointState,
} from './api'

/** "Xem lại đoạn này" goes back this far (5.4). */
const REWATCH_MS = 30_000

export type Stage =
  | { kind: 'loading' }
  /** The question could not be fetched. */
  | { kind: 'failed'; error: unknown }
  | {
      kind: 'asking'
      question: CheckpointQuestion
      answer: Answer | null
      sending: boolean
      sendFailed: boolean
    }
  | { kind: 'result'; question: CheckpointQuestion; feedback: AttemptFeedback }

/** The question was taken away meanwhile: nothing to answer, so the video goes on. */
export function isGone(stage: Stage): boolean {
  return stage.kind === 'failed' && stage.error instanceof ApiError && stage.error.status === 404
}

export type Asking = {
  marker: CheckpointMarker
  /** Made once per question shown, so that sending again records nothing new (3b). */
  attemptId: string
  stage: Stage
}

/** Where questions come from and answers go. */
export type CheckpointSource = {
  fetchQuestion: (checkpointId: string) => Promise<CheckpointQuestion>
  answer: (checkpointId: string, body: AttemptSubmit) => Promise<AttemptFeedback>
}

const SERVER: CheckpointSource = {
  fetchQuestion: fetchCheckpointQuestion,
  answer: answerCheckpoint,
}

/**
 * UC-05 steps 4–6, 2c, 4a: stops the video at a checkpoint not yet answered, fetches its
 * question once the server knows the video got there, sends the answer and goes on.
 * A finished lesson never stops (2c). A checkpoint that may not be skipped also stops a seek
 * past it, and its question offers no "Bỏ qua".
 */
export function useCheckpoints({
  initial,
  completedAtStart,
  player,
  sync,
  source = SERVER,
}: {
  initial: CheckpointMarker[]
  completedAtStart: boolean
  player: RefObject<PlayerHandle | null>
  /** Sends the progress kept so far. */
  sync: () => Promise<void>
  /** A preview asks and grades by itself. */
  source?: CheckpointSource
}) {
  const [markers, setMarkers] = useState(initial)
  const [asking, setAsking] = useState<Asking | null>(null)
  /** Asked, then let go without an answer (failed to load, skipped): not again this visit. */
  const dismissed = useRef(new Set<string>())
  /** Which question the latest request belongs to: a late answer for another is dropped. */
  const current = useRef<string | null>(null)
  const shownAt = useRef(0)

  const pending = (m: CheckpointMarker) => m.state === 'PENDING' && !dismissed.current.has(m.id)

  function setState(id: string, state: CheckpointState) {
    setMarkers((all) => all.map((m) => (m.id === id ? { ...m, state } : m)))
  }

  function update(attemptId: string, change: (stage: Stage) => Stage) {
    setAsking((a) => (a && a.attemptId === attemptId ? { ...a, stage: change(a.stage) } : a))
  }

  async function load(marker: CheckpointMarker, attemptId: string) {
    current.current = attemptId
    update(attemptId, () => ({ kind: 'loading' }))
    try {
      // The server gives the question out once it knows the video got there (8.5).
      await sync()
      const question = await source.fetchQuestion(marker.id)
      if (current.current !== attemptId) return
      shownAt.current = Date.now()
      if (question.previous) {
        // Answered meanwhile, in another tab: show that result (4a).
        const feedback = question.previous
        setState(marker.id, feedback.skipped ? 'SKIPPED' : 'ANSWERED')
        update(attemptId, () => ({ kind: 'result', question, feedback }))
      } else {
        update(attemptId, () => ({
          kind: 'asking',
          question,
          answer: null,
          sending: false,
          sendFailed: false,
        }))
      }
    } catch (error) {
      if (current.current !== attemptId) return
      update(attemptId, () => ({ kind: 'failed', error }))
    }
  }

  function ask(marker: CheckpointMarker, seek: boolean) {
    if (current.current) return
    player.current?.pause()
    if (seek) player.current?.seek(marker.atMs)
    const attemptId = uuid7()
    current.current = attemptId
    setAsking({ marker, attemptId, stage: { kind: 'loading' } })
    void load(marker, attemptId)
  }

  function close(then?: 'play' | 'rewatch') {
    const at = asking?.marker.atMs ?? 0
    current.current = null
    setAsking(null)
    player.current?.focus()
    if (then === 'rewatch') player.current?.seek(Math.max(at - REWATCH_MS, 0))
    if (then) player.current?.play()
  }

  /** Playing from fromMs to toMs went over a checkpoint not answered yet. */
  function onPlayed(fromMs: number, toMs: number) {
    if (completedAtStart || current.current) return
    const hit = markers.find((m) => pending(m) && fromMs <= m.atMs && m.atMs < toMs)
    if (hit) ask(hit, true)
  }

  /** A seek ahead stops at a checkpoint that may not be skipped, and asks there. */
  function stopBefore(fromMs: number, toMs: number): number | null {
    if (completedAtStart || current.current) return null
    const hit = markers.find(
      (m) => pending(m) && !m.allowSkip && fromMs <= m.atMs && m.atMs < toMs,
    )
    if (!hit) return null
    // After the seek has been decided: asking pauses and moves the player too.
    window.setTimeout(() => ask(hit, false))
    return hit.atMs
  }

  function choose(answer: Answer | null) {
    if (!asking) return
    update(asking.attemptId, (stage) =>
      stage.kind === 'asking' && !stage.sending ? { ...stage, answer, sendFailed: false } : stage,
    )
  }

  async function submit() {
    if (!asking || asking.stage.kind !== 'asking') return
    const { marker, attemptId } = asking
    const { question, answer, sending } = asking.stage
    if (sending || !answer?.selectedKeys?.length) return
    update(attemptId, (stage) => ({ ...stage, sending: true, sendFailed: false }))
    try {
      const feedback = await source.answer(marker.id, {
        attemptId,
        selectedKeys: answer.selectedKeys,
        skipped: false,
        responseTimeMs: Math.max(0, Date.now() - shownAt.current),
      })
      setState(marker.id, feedback.skipped ? 'SKIPPED' : 'ANSWERED')
      update(attemptId, () => ({ kind: 'result', question, feedback }))
    } catch {
      update(attemptId, (stage) => ({ ...stage, sending: false, sendFailed: true }))
    }
  }

  /** "Bỏ qua": closes at once and plays on (5.4); false when the checkpoint forbids it. */
  function skip(): boolean {
    if (!asking) return false
    const { marker, attemptId, stage } = asking
    if (!marker.allowSkip && !isGone(stage)) return false
    dismissed.current.add(marker.id)
    if (stage.kind === 'asking') {
      setState(marker.id, 'SKIPPED')
      // Not waited for: if it is lost, the question comes back next visit.
      void source.answer(marker.id, { attemptId, skipped: true }).catch(() => {})
    }
    close('play')
    return true
  }

  return {
    markers,
    asking,
    /** A question covers the video: the AI panel must stay shut meanwhile (5.4, UC-07). */
    busy: asking !== null,
    onPlayed,
    stopBefore,
    retry: () => {
      if (!asking) return
      if (asking.stage.kind === 'failed') void load(asking.marker, asking.attemptId)
      else void submit()
    },
    choose,
    submit: () => void submit(),
    skip,
    proceed: () => close('play'),
    rewatch: () => close('rewatch'),
  }
}
