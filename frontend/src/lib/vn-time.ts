/** Times typed in forms are Vietnam's, whatever the clock of the computer (UTC+7, no summer time). */

const OFFSET_MS = 7 * 3_600_000

/** "2026-12-01T01:00:00Z" → "2026-12-01T08:00", for <input type="datetime-local">. */
export function toVnInput(timestamp: string | null): string {
  if (!timestamp) return ''
  return new Date(Date.parse(timestamp) + OFFSET_MS).toISOString().slice(0, 16)
}

/** Back to a timestamp; null for an empty or unfinished field. */
export function fromVnInput(value: string): string | null {
  // Not left to Date.parse alone: browsers read ":00Z", an empty field, as the year 2000.
  if (!/^\d{4,6}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value)) return null
  const time = Date.parse(`${value}:00Z`)
  return Number.isNaN(time) ? null : new Date(time - OFFSET_MS).toISOString()
}
