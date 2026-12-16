const MIN_READING_MS = 5_000

/**
 * Calls back once the lesson has been open for 5 seconds while the tab is visible: below
 * that, nobody has studied it. Returns how to stop waiting.
 */
export function afterReading(callback: () => void): () => void {
  let readMs = 0
  let lastTick = performance.now()
  const ticker = window.setInterval(() => {
    const now = performance.now()
    // Capped: a laptop that slept did not read.
    if (document.visibilityState === 'visible') readMs += Math.min(now - lastTick, 1_000)
    lastTick = now
    if (readMs < MIN_READING_MS) return
    window.clearInterval(ticker)
    callback()
  }, 250)
  return () => window.clearInterval(ticker)
}
