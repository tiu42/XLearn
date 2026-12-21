/** Times typed in forms are Vietnam's, whatever the clock of the computer (UTC+7, no summer time). */

const OFFSET_MS = 7 * 3_600_000

/** "2026-12-01T01:00:00Z" → "2026-12-01T08:00", for <input type="datetime-local">. */
export function toVnInput(timestamp: string | null): string {
  if (!timestamp) return ''
  return new Date(Date.parse(timestamp) + OFFSET_MS).toISOString().slice(0, 16)
}

/** Back to a timestamp; null for an empty or unfinished field. */
export function fromVnInput(value: string): string | null {
  const time = Date.parse(`${value}:00Z`)
  return Number.isNaN(time) ? null : new Date(time - OFFSET_MS).toISOString()
}
