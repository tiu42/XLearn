/**
 * Sends a large file in parts straight to object storage (UC-16 2a, 2d). A part that fails is sent
 * again, for as long as the network is away; only the parts not there yet are.
 */
import { api } from '@/lib/api'
import { ApiError, toApiError } from '@/lib/problem'

const PARALLEL = 3
const MAX_WAIT_MS = 30_000
/** Answers of the storage that say no; a network that is away does not count. */
const MAX_REFUSALS = 4

export type UploadProgress = {
  sentBytes: number
  /** The network is away; it goes on by itself. */
  waiting: boolean
}

class PartRefused extends Error {}

/** One part, with its progress: fetch cannot tell how much it has sent. */
function put(url: string, body: Blob, signal: AbortSignal, onSent: (bytes: number) => void) {
  return new Promise<void>((resolve, reject) => {
    const request = new XMLHttpRequest()
    const abort = () => request.abort()
    request.open('PUT', url)
    request.upload.onprogress = (event) => onSent(event.loaded)
    request.onload = () => {
      if (request.status >= 200 && request.status < 300) resolve()
      else reject(new PartRefused(`HTTP ${request.status}`))
    }
    request.onerror = () => reject(new TypeError('Network error'))
    request.onabort = () => reject(new DOMException('Aborted', 'AbortError'))
    request.onloadend = () => signal.removeEventListener('abort', abort)
    if (signal.aborted) return abort()
    signal.addEventListener('abort', abort)
    request.send(body)
  })
}

/** Ends early when the network is back. */
function pause(ms: number, signal: AbortSignal) {
  return new Promise<void>((resolve) => {
    const done = () => {
      window.clearTimeout(timer)
      window.removeEventListener('online', done)
      signal.removeEventListener('abort', done)
      resolve()
    }
    const timer = window.setTimeout(done, ms)
    window.addEventListener('online', done)
    signal.addEventListener('abort', done)
  })
}

/** Worth trying again: the network, or a server that is down. */
const isOutage = (error: unknown) =>
  error instanceof TypeError || (error instanceof ApiError && error.status >= 500)

export async function persist<T>(
  attempt: () => Promise<T>,
  signal: AbortSignal,
  onWaiting: (waiting: boolean) => void,
): Promise<T> {
  let refusals = 0
  for (let tries = 0; ; tries += 1) {
    signal.throwIfAborted()
    try {
      const result = await attempt()
      onWaiting(false)
      return result
    } catch (error) {
      signal.throwIfAborted()
      if (error instanceof PartRefused) refusals += 1
      else if (!isOutage(error)) throw error
      if (refusals >= MAX_REFUSALS) throw error
      onWaiting(true)
      await pause(Math.min(MAX_WAIT_MS, 1000 * 2 ** tries), signal)
    }
  }
}

/** Resolves with the id of the uploaded file, which the server then processes. */
export async function uploadFile(
  file: File,
  signal: AbortSignal,
  onProgress: (progress: UploadProgress) => void,
  /** ATTACHMENT: a file learners download, ready as soon as it is sent. */
  purpose: 'LESSON_MEDIA' | 'ATTACHMENT' = 'LESSON_MEDIA',
): Promise<string> {
  const started = await api.POST('/media', {
    body: { filename: file.name, sizeBytes: file.size, purpose },
    signal,
  })
  if (!started.data) throw toApiError(started.response, started.error)
  const { mediaId, partSizeBytes, partCount } = started.data
  const params = { path: { mediaId } }

  // One failing for good, or the person canceling, stops the others.
  const stop = new AbortController()
  const every = AbortSignal.any([signal, stop.signal])
  const sent = new Map<number, number>()
  const away = new Set<number>()
  const report = () => {
    let sentBytes = 0
    for (const bytes of sent.values()) sentBytes += bytes
    onProgress({ sentBytes: Math.min(sentBytes, file.size), waiting: away.size > 0 })
  }
  const onWaiting = (part: number) => (waiting: boolean) => {
    if (waiting) away.add(part)
    else away.delete(part)
    report()
  }

  async function send(part: number) {
    const from = (part - 1) * partSizeBytes
    const body = file.slice(from, from + partSizeBytes)
    await persist(
      async () => {
        // A new address each time: the last one may have run out.
        const { data, error, response } = await api.POST('/media/{mediaId}/parts', {
          params,
          body: { partNumbers: [part] },
          signal: every,
        })
        if (!data) throw toApiError(response, error)
        await put(data.parts[0].url, body, every, (bytes) => {
          sent.set(part, bytes)
          report()
        })
      },
      every,
      onWaiting(part),
    )
    sent.set(part, body.size)
    report()
  }

  let next = 1
  async function worker() {
    while (next <= partCount) {
      const part = next
      next += 1
      await send(part)
    }
  }

  try {
    await Promise.all(Array.from({ length: Math.min(PARALLEL, partCount) }, worker))
    await persist(
      async () => {
        const { data, error, response } = await api.POST('/media/{mediaId}/complete', {
          params,
          signal: every,
        })
        if (!data) throw toApiError(response, error)
      },
      every,
      onWaiting(0),
    )
    return mediaId
  } catch (error) {
    stop.abort()
    // Lets the server drop the parts; it does so by itself after a day if this fails.
    void api.DELETE('/media/{mediaId}', { params }).catch(() => {})
    throw error
  }
}
