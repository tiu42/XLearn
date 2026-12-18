import { ArrowRight } from 'lucide-react'

import { Pill } from '@/components/app/course/Pill'
import { Button } from '@/components/ui/button'

import { formatClock } from './format'

/** The summary before submitting (UC-08 step 4; Figma 410:23302). */
export function QuizSummary({
  questions,
  deadlineAt,
  error,
  submitting,
  onPick,
  onBack,
  onSubmit,
}: {
  questions: { position: number; answered: boolean; flagged: boolean }[]
  deadlineAt: string | null | undefined
  error: string | null
  submitting: boolean
  onPick: (position: number) => void
  onBack: () => void
  onSubmit: () => void
}) {
  const unanswered = questions.filter((q) => !q.answered).map((q) => q.position)
  const head = 'text-xs leading-4 font-medium text-muted-foreground'
  return (
    <div className="flex flex-col gap-6">
      <div className="overflow-hidden rounded-xl border">
        <table className="w-full text-left text-sm leading-[21px]">
          <thead className="border-b bg-background">
            <tr>
              <th scope="col" className={`w-[80px] px-3 py-2.5 ${head}`}>
                Câu
              </th>
              <th scope="col" className={`py-2.5 ${head}`}>
                Trạng thái
              </th>
              <th scope="col" className="px-3">
                <span className="sr-only">Mở câu</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {questions.map((q) => (
              <tr key={q.position} className="border-b bg-surface last:border-b-0">
                <td className="px-3 py-2.5">Câu {q.position}</td>
                <td className="py-2.5">
                  {q.answered ? (
                    <Pill tone={q.flagged ? 'warning' : 'success'}>
                      {q.flagged ? 'Đã trả lời · Đánh dấu xem lại' : 'Đã trả lời'}
                    </Pill>
                  ) : (
                    <Pill tone="brand">{q.flagged ? 'Chưa trả lời · Đánh dấu' : 'Chưa trả lời'}</Pill>
                  )}
                </td>
                <td className="px-3 py-2.5 text-right">
                  <button
                    type="button"
                    onClick={() => onPick(q.position)}
                    className="rounded font-semibold text-primary-700 outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
                  >
                    {q.answered ? 'Xem lại' : 'Trả lời câu này'}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div
        className={`rounded-xl p-4 ${unanswered.length ? 'bg-brand-subtle' : 'bg-background'}`}
      >
        <p className="text-base leading-6 font-semibold">
          {unanswered.length
            ? `Còn ${unanswered.length} câu chưa trả lời (${unanswered.map((n) => `câu ${n}`).join(', ')})`
            : 'Bạn đã trả lời tất cả các câu'}
        </p>
        <p className="mt-1 text-[13px] leading-5 text-text-secondary">
          {[
            unanswered.length ? 'Câu chưa trả lời được tính 0 điểm.' : null,
            deadlineAt ? `Lượt làm phải được nộp trước ${formatClock(deadlineAt)};` : null,
            deadlineAt ? 'sau khi nộp không sửa được câu trả lời.' : 'Sau khi nộp không sửa được câu trả lời.',
          ]
            .filter(Boolean)
            .join(' ')}
        </p>
      </div>

      {error ? (
        <p role="alert" className="text-sm leading-[21px] text-primary-700">
          {error}
        </p>
      ) : null}
      <div className="flex flex-wrap justify-end gap-2.5">
        <Button variant="outline" size="m" className="bg-surface" onClick={onBack}>
          Quay lại làm bài
        </Button>
        <Button size="m" onClick={onSubmit} disabled={submitting}>
          {submitting ? 'Đang nộp…' : 'Nộp bài và kết thúc'}
          <ArrowRight />
        </Button>
      </div>
    </div>
  )
}
