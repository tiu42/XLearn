import { cn } from '@/lib/utils'

import type { CheckpointMarker } from './api'

/**
 * The checkpoints on the progress bar (UC-05 step 2; Figma 325:14400): white while not
 * answered, grey once answered or skipped (5.4, decided 18/12/2026). Shown also when the
 * lesson is finished, where the video no longer stops (2c).
 */
export function CheckpointTrack({
  markers,
  durationMs,
  activeId,
}: {
  markers: CheckpointMarker[]
  durationMs: number
  /** The one being edited (UC-16 2b). */
  activeId?: string
}) {
  if (durationMs <= 0) return null
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0">
      {markers
        .filter((m) => m.atMs <= durationMs)
        .map((m) => (
          <span
            key={m.id}
            className={cn(
              'absolute top-1/2 size-2 -translate-1/2 rounded-full ring-[1.5px] ring-[#3a404d]',
              m.state === 'PENDING' ? 'bg-white' : 'bg-[#8a8f99]',
              m.id === activeId && 'size-3 bg-primary ring-white',
            )}
            style={{ left: `${((m.atMs / durationMs) * 100).toFixed(3)}%` }}
          />
        ))}
    </div>
  )
}
