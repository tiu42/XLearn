/**
 * Reading progress on its way to the server (UC-06 3a). It stays in localStorage until the
 * server has it, so closing the tab or losing the network loses nothing. One entry per
 * lesson: only the latest state matters, and sending it twice changes nothing.
 */
import { api } from '@/lib/api'
import type { components } from '@/lib/api-client/client'

type LearningEvent = components['schemas']['LearningEvent']

type Entry = {
  open?: boolean
  /** Index of the top-level block being read. */
  block?: number
  end?: boolean
  /** Slide being viewed, from 1. */
  slide?: number
  /** Number of the last slide, once it has been reached: the lesson is finished. */
  lastSlide?: number
}
type Queue = Record<string, Entry>

/** 3 events each, within the 100 of one batch. */
const LESSONS_PER_BATCH = 30

// Stands in for localStorage where it is blocked or full.
const memory = new Map<string, string>()

const keyOf = (userId: string) => `xl_learning_queue:${userId}`

function read(userId: string): Queue {
  const key = keyOf(userId)
  try {
    return JSON.parse(memory.get(key) ?? localStorage.getItem(key) ?? '{}') as Queue
  } catch {
    return {}
  }
}

function write(userId: string, queue: Queue) {
  const key = keyOf(userId)
  const value = JSON.stringify(queue)
  try {
    localStorage.setItem(key, value)
    memory.delete(key)
  } catch {
    memory.set(key, value)
  }
}

export function enqueue(userId: string, lessonId: string, change: Entry) {
  const queue = read(userId)
  queue[lessonId] = { ...queue[lessonId], ...change }
  write(userId, queue)
}

export function queued(userId: string, lessonId: string): Entry | undefined {
  return read(userId)[lessonId]
}

function toEvents(lessonId: string, entry: Entry): LearningEvent[] {
  const events: LearningEvent[] = []
  const add = (event: Pick<LearningEvent, 'type' | 'blockIndex' | 'slideNo'>) =>
    // Not crypto.randomUUID(): it is missing on plain http, as in a LAN demo.
    events.push({ clientEventId: uuid(), lessonId, ...event })
  if (entry.open) add({ type: 'LESSON_OPEN' })
  if (entry.block !== undefined) add({ type: 'TEXT_PROGRESS', blockIndex: entry.block })
  if (entry.end) add({ type: 'TEXT_SCROLL_END' })
  // A finished lesson starts over next time, so where it was left no longer matters.
  const slideNo = entry.lastSlide ?? entry.slide
  if (slideNo !== undefined) add({ type: 'SLIDE_VIEW', slideNo })
  return events
}

function uuid(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  bytes[6] = (bytes[6] & 0x0f) | 0x40
  bytes[8] = (bytes[8] & 0x3f) | 0x80
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
  return hex.replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/, '$1-$2-$3-$4-$5')
}

type Sent = 'nothing' | 'failed' | { statusChanged: boolean }

async function sendBatch(userId: string): Promise<Sent> {
  const batch = Object.entries(read(userId)).slice(0, LESSONS_PER_BATCH)
  if (batch.length === 0) return 'nothing'
  try {
    const { response } = await api.POST('/learning-events', {
      body: { events: batch.flatMap(([lessonId, entry]) => toEvents(lessonId, entry)) },
      keepalive: true, // also goes out while the page is closing
    })
    // 400: the server will never take it, so it must not block what comes after.
    if (!response.ok && response.status !== 400) return 'failed'
  } catch {
    return 'failed'
  }
  // Keep what changed while the request was running.
  const queue = read(userId)
  for (const [lessonId, entry] of batch) {
    if (JSON.stringify(queue[lessonId]) === JSON.stringify(entry)) delete queue[lessonId]
  }
  write(userId, queue)
  return { statusChanged: batch.some(([, entry]) => entry.open || entry.end || entry.lastSlide) }
}

let running: Promise<boolean> | null = null

/** Sends what is waiting; true when a lesson was opened or finished on the server. */
export function flush(userId: string): Promise<boolean> {
  running ??= (async () => {
    let statusChanged = false
    for (;;) {
      const sent = await sendBatch(userId)
      if (typeof sent === 'string') return statusChanged
      statusChanged ||= sent.statusChanged
    }
  })().finally(() => {
    running = null
  })
  return running
}
