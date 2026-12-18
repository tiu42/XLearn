import { useEffect } from 'react'

import { flush, type Flushed } from '@/lib/offline-queue'
import { queryClient } from '@/lib/query-client'

/** How often an open lesson sends its position. */
export const SEND_EVERY_MS = 10_000

/** Sends waiting progress, then refreshes the pages that show it. */
export async function syncProgress(userId: string): Promise<Flushed['statuses']> {
  const { statusChanged, statuses } = await flush(userId)
  if (!statusChanged) return statuses
  await Promise.all([
    queryClient.invalidateQueries({ queryKey: ['course'] }),
    queryClient.invalidateQueries({ queryKey: ['catalog'] }),
    queryClient.invalidateQueries({ queryKey: ['me', 'enrollments'] }),
  ])
  return statuses
}

/** For the learner layouts: sends what was kept offline, now and when the network is back. */
export function useProgressSync(userId: string) {
  useEffect(() => {
    const sync = () => void syncProgress(userId)
    sync()
    window.addEventListener('online', sync)
    return () => window.removeEventListener('online', sync)
  }, [userId])
}
