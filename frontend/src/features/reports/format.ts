/** "7,9" — Vietnamese decimal comma, one digit. */
export function decimal(value: number): string {
  return value.toLocaleString('vi-VN', { maximumFractionDigits: 1 })
}

/** "43%" without pretending 100 % while someone is left. */
export function pct(value: number): string {
  return `${value >= 100 ? 100 : Math.min(99, Math.round(value))}%`
}

/** "05:40" for a moment in a video. */
export function videoTime(ms: number): string {
  const s = Math.floor(ms / 1000)
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
}

const TIME = new Intl.DateTimeFormat('vi-VN', {
  timeZone: 'Asia/Ho_Chi_Minh',
  hour: '2-digit',
  minute: '2-digit',
})

/** "Số liệu lúc 14:05": reports are computed when asked, not on a schedule. */
export function generatedLabel(iso: string): string {
  return `Số liệu lúc ${TIME.format(new Date(iso))}`
}
