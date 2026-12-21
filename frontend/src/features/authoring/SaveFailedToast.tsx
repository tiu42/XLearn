import { Toast } from '@/components/ui/toast'

import type { SaveFailure } from './use-save-failure'

const SHOWN = 3

/** Why saving failed, wherever the page is scrolled to. */
export function SaveFailedToast({
  failure,
  title = 'Chưa lưu được khóa học',
  onClose,
}: {
  failure: SaveFailure | null
  title?: string
  onClose: () => void
}) {
  if (!failure) return null
  const { id, messages } = failure
  return (
    // A new one for each try, so that pressing save again is answered again.
    <Toast key={id} title={title} onOpenChange={(open) => !open && onClose()}>
      <ul>
        {messages.slice(0, SHOWN).map((message) => (
          <li key={message}>{message}</li>
        ))}
        {messages.length > SHOWN ? <li>và {messages.length - SHOWN} lỗi khác</li> : null}
      </ul>
    </Toast>
  )
}
