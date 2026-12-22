/** The file name from Content-Disposition (the ASCII one), else ``fallback``. */
export function fileNameOf(response: Response, fallback: string): string {
  const header = response.headers.get('Content-Disposition') ?? ''
  return /filename="([^"]+)"/.exec(header)?.[1] ?? fallback
}

/** Saves a blob fetched through the API client (which adds the Bearer token). */
export function saveBlob(blob: Blob, name: string): void {
  const url = URL.createObjectURL(blob)
  try {
    const link = document.createElement('a')
    link.href = url
    link.download = name
    document.body.append(link)
    link.click()
    link.remove()
  } finally {
    // After the click has started the download.
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
}
