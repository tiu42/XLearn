const SIZE = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 1 })

export function sizeLabel(bytes: number): string {
  const mb = bytes / 1024 ** 2
  if (mb >= 1024) return `${SIZE.format(mb / 1024)} GB`
  return mb >= 10 ? `${Math.round(mb)} MB` : `${SIZE.format(Math.max(mb, 0.1))} MB`
}
