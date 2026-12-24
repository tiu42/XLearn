import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { RefreshCw } from 'lucide-react'

import { Alert, AlertDescription } from '@/components/ui/alert'
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { errorMessage } from '@/lib/problem'

import { regradeCandidatesQuery, useRegrade, type RegradeCandidate } from './api'

/** UC-20 6b: questions edited in the bank after candidates answered them. Each can be
 * regraded with its new answer; nothing changes until the instructor asks. */
export function RegradeNotice({ examId }: { examId: string }) {
  const { data } = useQuery(regradeCandidatesQuery(examId))
  const [chosen, setChosen] = useState<RegradeCandidate | null>(null)
  const [done, setDone] = useState<string | null>(null)
  const mutation = useRegrade(examId)

  if (!data?.length && !done) return null
  return (
    <>
      {done ? (
        <Alert
          variant="success"
          role="status"
          className="mb-5"
          onDismiss={() => setDone(null)}
        >
          <AlertDescription className="text-[13px] leading-5">{done}</AlertDescription>
        </Alert>
      ) : null}
      {data?.length ? (
        <Alert variant="warning" role="note" className="mb-5" dismissible>
          <RefreshCw />
          <AlertDescription className="text-[13px] leading-5">
            <p className="mb-2">
              {data.length} câu hỏi đã được sửa sau khi thí sinh nộp bài. Bài làm vẫn được chấm theo
              đáp án cũ cho đến khi bạn chấm lại.
            </p>
            <ul className="flex max-h-28 flex-col gap-2 overflow-y-auto">
              {data.map((q) => (
                <li key={q.questionId} className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <span className="min-w-0 flex-1 break-words text-foreground">
                    {q.stem}{' '}
                    <span className="text-muted-foreground">
                      · phiên bản {q.currentVersionNo} · {q.outdated}/{q.attempts} bài theo bản cũ
                    </span>
                  </span>
                  <Button
                    size="s"
                    variant="outline"
                    className="bg-surface"
                    onClick={() => {
                      mutation.reset()
                      setChosen(q)
                    }}
                  >
                    Chấm lại
                  </Button>
                </li>
              ))}
            </ul>
          </AlertDescription>
        </Alert>
      ) : null}
      <AlertDialog
        open={chosen !== null}
        onOpenChange={(next) => !mutation.isPending && !next && setChosen(null)}
      >
        <AlertDialogContent>
          <AlertDialogTitle>Chấm lại câu hỏi?</AlertDialogTitle>
          <AlertDialogDescription>
            <span className="mb-1 block font-semibold break-words text-foreground">
              {chosen?.stem}
            </span>
            {chosen?.attempts} bài đã nộp có câu này sẽ được chấm lại theo đáp án mới và tính lại
            điểm. Điểm bạn đã chấm tay được giữ nguyên; chứng chỉ đã cấp không tự thu hồi.
          </AlertDialogDescription>
          {mutation.isError ? (
            <p role="alert" className="text-[13px] leading-5 text-primary-700">
              {errorMessage(mutation.error)}
            </p>
          ) : null}
          <AlertDialogFooter>
            <AlertDialogCancel asChild>
              <Button
                variant="outline"
                size="m"
                className="border-input bg-surface"
                disabled={mutation.isPending}
              >
                Hủy
              </Button>
            </AlertDialogCancel>
            <Button
              size="m"
              disabled={mutation.isPending || !chosen}
              onClick={() =>
                chosen &&
                mutation.mutate(chosen.questionId, {
                  onSuccess: (result) => {
                    setChosen(null)
                    setDone(
                      `Đã chấm lại ${result.attempts} bài; ${result.changed} bài thay đổi điểm hoặc trạng thái.`,
                    )
                  },
                })
              }
            >
              {mutation.isPending ? 'Đang chấm lại…' : 'Chấm lại'}
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  )
}
