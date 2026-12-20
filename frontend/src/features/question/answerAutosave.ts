/**
 * Autosave of the answers of an attempt, for quizzes (UC-08 step 3; decided 18/12/2026) and
 * exams (UC-11 step 4, 4b).
 *
 * - Every change is sent at once (the page debounces typing), one request per question.
 * - One request in flight per question. A change made meanwhile waits and is sent next, so an
 *   older answer can never overwrite a newer one on the server.
 * - What the server has not confirmed stays in localStorage under the attempt, and is sent
 *   again when the network comes back or the page is opened again. The server decides: an
 *   answer that reaches it after the deadline does not count (409 ATTEMPT_CLOSED).
 */
import { useSyncExternalStore } from 'react'

import { ApiError } from '@/lib/problem'

import type { Answer } from './answer'

export type Change = { response?: Answer | null; flagged?: boolean }
/** Sends one change; resolves with the server's savedAt. */
export type SaveAnswer = (position: number, change: Change) => Promise<string>
/** closed: the attempt was submitted elsewhere or its time is up (409 ATTEMPT_CLOSED). */
export type SaveState = 'idle' | 'saving' | 'saved' | 'failed' | 'closed'

type Snapshot = { state: SaveState; lastSavedAt: string | null }

const RETRY_MS = [2_000, 5_000, 10_000, 30_000]
// Stands in for localStorage where it is blocked or full.
const memory = new Map<string, string>()

/** `key` names the attempt in localStorage, e.g. `xl_quiz_answers:<attemptId>`. */
function readStored(key: string): Record<number, Change> {
  try {
    return JSON.parse(memory.get(key) ?? localStorage.getItem(key) ?? '{}') as Record<
      number,
      Change
    >
  } catch {
    return {}
  }
}

function writeStored(key: string, pending: Map<number, Change>) {
  try {
    if (pending.size === 0) {
      localStorage.removeItem(key)
    } else {
      localStorage.setItem(key, JSON.stringify(Object.fromEntries(pending)))
    }
    memory.delete(key)
  } catch {
    memory.set(key, JSON.stringify(Object.fromEntries(pending)))
  }
}

/** Changes kept from an earlier visit that the server may not have. */
export function storedChanges(key: string): Record<number, Change> {
  return readStored(key)
}

export function forgetStored(key: string) {
  writeStored(key, new Map())
}

export class AnswerSaver {
  private pending = new Map<number, Change>()
  private inFlight = new Map<number, Promise<void>>()
  private failures = 0
  private retryTimer: ReturnType<typeof setTimeout> | undefined
  private listeners = new Set<() => void>()
  private snapshot: Snapshot
  private closed = false

  private readonly key: string
  private readonly save: SaveAnswer

  constructor(key: string, lastSavedAt: string | null, save: SaveAnswer) {
    this.key = key
    this.save = save
    this.snapshot = { state: lastSavedAt ? 'saved' : 'idle', lastSavedAt }
    for (const [position, change] of Object.entries(readStored(key))) {
      this.pending.set(Number(position), change)
    }
  }

  /** Sends what an earlier visit left unsaved; call once the page shows the attempt. */
  start() {
    if (this.snapshot.state === 'closed') return
    this.closed = false
    window.addEventListener('online', this.retryNow)
    this.sendAll()
  }

  stop() {
    window.removeEventListener('online', this.retryNow)
    clearTimeout(this.retryTimer)
    this.closed = true
  }

  change(position: number, change: Change) {
    this.pending.set(position, { ...this.pending.get(position), ...change })
    writeStored(this.key, this.pending)
    this.send(position)
  }

  /** Resolves once the server has every change; rejects if one could not be saved. */
  async flush(): Promise<void> {
    clearTimeout(this.retryTimer)
    this.sendAll()
    while (this.inFlight.size > 0) {
      await Promise.all(this.inFlight.values())
    }
    if (this.pending.size > 0) throw new Error('Chưa lưu được câu trả lời')
  }

  subscribe = (listener: () => void) => {
    this.listeners.add(listener)
    return () => this.listeners.delete(listener)
  }

  getSnapshot = () => this.snapshot

  private retryNow = () => {
    clearTimeout(this.retryTimer)
    this.sendAll()
  }

  private sendAll() {
    for (const position of [...this.pending.keys()]) this.send(position)
  }

  private send(position: number) {
    if (this.closed || this.inFlight.has(position)) return
    const change = this.pending.get(position)
    if (!change) return
    this.pending.delete(position)
    this.set({ state: 'saving' })
    const request = this.put(position, change).then((sent) => {
      this.inFlight.delete(position)
      // After a failure the retry timer sends it again, not this.
      if (sent && this.pending.has(position)) this.send(position)
      else if (!this.closed && this.inFlight.size === 0 && this.pending.size === 0)
        this.set({ state: 'saved' })
    })
    this.inFlight.set(position, request)
  }

  /** False when it has to be sent again later. */
  private async put(position: number, change: Change): Promise<boolean> {
    try {
      const savedAt = await this.save(position, change)
      this.failures = 0
      writeStored(this.key, this.pending)
      this.set({ lastSavedAt: savedAt })
      return true
    } catch (error) {
      if (error instanceof ApiError && error.code === 'ATTEMPT_CLOSED') {
        this.pending.clear()
        writeStored(this.key, this.pending)
        this.stop()
        this.set({ state: 'closed' })
        return false
      }
      if (error instanceof ApiError && error.status < 500 && error.status !== 401) {
        return true // the server will never take it (a question that is not there): drop it
      }
      // Network or server trouble: keep it, under anything newer, and try again later.
      this.pending.set(position, { ...change, ...this.pending.get(position) })
      writeStored(this.key, this.pending)
      this.set({ state: 'failed' })
      this.scheduleRetry()
      return false
    }
  }

  private scheduleRetry() {
    clearTimeout(this.retryTimer)
    const delay = RETRY_MS[Math.min(this.failures, RETRY_MS.length - 1)]
    this.failures += 1
    this.retryTimer = setTimeout(() => this.sendAll(), delay)
  }

  private set(change: Partial<Snapshot>) {
    this.snapshot = { ...this.snapshot, ...change }
    for (const listener of this.listeners) listener()
  }
}

export function useSaveState(saver: AnswerSaver): Snapshot {
  return useSyncExternalStore(saver.subscribe, saver.getSnapshot)
}
