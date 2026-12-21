import type { MediaAsset } from './api'

/** The length of a video as the "estimated minutes" of its lesson; null until it is known. */
export function videoMinutes(video: MediaAsset | null): number | null {
  if (!video?.durationMs || video.status !== 'READY') return null
  return Math.max(1, Math.round(video.durationMs / 60_000))
}
