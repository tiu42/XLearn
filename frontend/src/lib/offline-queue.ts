/**
 * Learning progress on its way to the server (UC-05 3b, UC-06 3a). It stays in localStorage until the
 * server has it, so closing the tab or losing the network loses nothing. One entry per
 * lesson: only the latest state matters, and sending it twice changes nothing.
 */
import { api } from '@/lib/api'
import type { components } from '@/lib/api-client/client'

type LearningEvent = components['schemas']['LearningEvent']
type LessonStatus = components['schemas']['LessonProgressStatus']

/** [from, to) of a video, in ms. */
export type Span = [number, number]

type Entry = {
  open?: boolean
  /** Index of the top-level block being read. */
  block?: number
  end?: boolean
  /** Slide being viewed, from 1. */
  slide?: number
  /** Number of the last slide, once it has been reached: the lesson is finished. */
  lastSlide?: number
  video?: {
    /** Where to resume, in ms. */
    position: number
    /** What has been played without skipping; parts played twice may be sent again. */
    played: Span[]
    /** Finished when the page was opened: finishing it again changes no other page. */
    wasCompleted: boolean
  }
}
type Queue = Record<string, Entry>

const EVENTS_PER_BATCH = 100
// The most parts one VIDEO_PROGRESS may carry.
const SPANS_PER_EVENT = 50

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
  const add = (
    event: Pick<LearningEvent, 'type' | 'blockIndex' | 'slideNo' | 'positionMs' | 'played'>,
  ) =>
    // Not crypto.randomUUID(): it is missing on plain http, as in a LAN demo.
    events.push({ clientEventId: uuid(), lessonId, ...event })
  if (entry.open) add({ type: 'LESSON_OPEN' })
  if (entry.block !== undefined) add({ type: 'TEXT_PROGRESS', blockIndex: entry.block })
  if (entry.end) add({ type: 'TEXT_SCROLL_END' })
  // A finished lesson starts over next time, so where it was left no longer matters.
  const slideNo = entry.lastSlide ?? entry.slide
  if (slideNo !== undefined) add({ type: 'SLIDE_VIEW', slideNo })
  if (entry.video) {
    const { position, played } = entry.video
    // The position goes last, with the part being played, which may end there.
    for (let i = 0; i === 0 || i < played.length; i += SPANS_PER_EVENT) {
      const part = played.slice(i, i + SPANS_PER_EVENT)
      add({
        type: 'VIDEO_PROGRESS',
        positionMs: Math.round(position),
        played: part.map(([from, to]) => ({ fromMs: Math.round(from), toMs: Math.round(to) })),
      })
    }
  }
  return events
}

function uuid(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  bytes[6] = (bytes[6] & 0x0f) | 0x40
  bytes[8] = (bytes[8] & 0x3f) | 0x80
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
  return hex.replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/, '$1-$2-$3-$4-$5')
}

type Statuses = Map<string, LessonStatus>
type Sent = 'nothing' | 'failed' | { statusChanged: boolean; statuses: Statuses }

async function sendBatch(userId: string): Promise<Sent> {
  // Whole lessons, as many as fit; at least one, even past the limit, so none is stuck.
  const batch: [string, Entry][] = []
  const events: LearningEvent[] = []
  for (const [lessonId, entry] of Object.entries(read(userId))) {
    const more = toEvents(lessonId, entry)
    if (batch.length > 0 && events.length + more.length > EVENTS_PER_BATCH) break
    batch.push([lessonId, entry])
    events.push(...more)
  }
  if (batch.length === 0) return 'nothing'
  const statuses: Statuses = new Map()
  try {
    const { data, response } = await api.POST('/learning-events', {
      body: { events: events.slice(0, EVENTS_PER_BATCH) },
      keepalive: true, // also goes out while the page is closing
    })
    // 400: the server will never take it, so it must not block what comes after.
    if (!response.ok && response.status !== 400) return 'failed'
    for (const lesson of data?.lessons ?? []) statuses.set(lesson.lessonId, lesson.status)
  } catch {
    return 'failed'
  }
  // Keep what changed while the request was running.
  const queue = read(userId)
  for (const [lessonId, entry] of batch) {
    if (JSON.stringify(queue[lessonId]) === JSON.stringify(entry)) delete queue[lessonId]
  }
  write(userId, queue)
  const statusChanged = batch.some(
    ([lessonId, entry]) =>
      entry.open ||
      entry.end ||
      entry.lastSlide ||
      (entry.video && !entry.video.wasCompleted && statuses.get(lessonId) === 'COMPLETED'),
  )
  return { statusChanged, statuses }
}

export type Flushed = {
  /** A lesson was opened or finished on the server. */
  statusChanged: boolean
  /** The status of each lesson sent. */
  statuses: Statuses
}

let running: Promise<Flushed> | null = null

/** Sends what is waiting. */
export function flush(userId: string): Promise<Flushed> {
  running ??= (async () => {
    const flushed: Flushed = { statusChanged: false, statuses: new Map() }
    for (;;) {
      const sent = await sendBatch(userId)
      if (typeof sent === 'string') return flushed
      flushed.statusChanged ||= sent.statusChanged
      for (const [lessonId, status] of sent.statuses) flushed.statuses.set(lessonId, status)
    }
  })().finally(() => {
    running = null
  })
  return running
}
