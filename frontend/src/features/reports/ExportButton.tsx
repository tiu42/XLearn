import { useState } from 'react'
import { Download } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { errorMessage } from '@/lib/problem'

/** "Xuất Excel": downloads through the API client; a failure is said under the button. */
export function ExportButton({ onExport }: { onExport: () => Promise<void> }) {
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  async function run() {
    setBusy(true)
    setProblem(null)
    try {
      await onExport()
    } catch (error) {
      setProblem(errorMessage(error))
    } finally {
      setBusy(false)
    }
  }
  return (
    <span className="flex flex-col items-end gap-1">
      <Button
        variant="outline"
        size="m"
        className="bg-surface"
        disabled={busy}
        onClick={() => void run()}
      >
        {busy ? 'Đang xuất…' : 'Xuất Excel'}
        <Download aria-hidden />
      </Button>
      {problem ? (
        <span role="alert" className="text-[13px] leading-5 text-primary-700">
          {problem}
        </span>
      ) : null}
    </span>
  )
}
