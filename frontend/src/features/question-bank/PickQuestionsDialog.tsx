import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'

import { FilterMenu } from '@/components/app/FilterMenu'
import { Pagination } from '@/components/app/Pagination'
import { SearchBox } from '@/components/app/course/Toolbar'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogBody,
  DialogClose,
  DialogContent,
  DialogFooter,
} from '@/components/ui/dialog'
import { errorMessage } from '@/lib/problem'
import { useCursorPager } from '@/lib/use-cursor-pager'
import { cn } from '@/lib/utils'

import {
  QUESTIONS_PAGE_SIZE,
  questionsParams,
  questionsQuery,
  topicsQuery,
  type QuestionRow,
} from './api'
import { DIFFICULTY_LABEL, optionsOf, shareLabel, TYPE_LABEL } from './format'
import type { QuestionsSearch } from './search'

/** "Chọn câu từ ngân hàng" (Figma 337:16203): approved questions, several at once. */
export function PickQuestionsDialog({
  courseId,
  takenIds,
  whyNot,
  onPick,
  onClose,
}: {
  courseId: string
  takenIds: Set<string>
  /** Why a question cannot be used here, or null. */
  whyNot: (question: QuestionRow) => string | null
  onPick: (questions: QuestionRow[]) => void
  onClose: () => void
}) {
  const [search, setSearch] = useState<QuestionsSearch>({ status: 'APPROVED' })
  const [picked, setPicked] = useState<Map<string, QuestionRow>>(new Map())
  const pager = useCursorPager(JSON.stringify(search))
  const query = useQuery(questionsQuery(courseId, questionsParams(search, pager.cursor)))
  const topics = useQuery(topicsQuery(courseId))
  const change = (patch: Partial<QuestionsSearch>) => setSearch((now) => ({ ...now, ...patch }))
  const questions = query.data?.items
  const nextCursor = query.data?.page.nextCursor

  function toggle(question: QuestionRow) {
    setPicked((now) => {
      const next = new Map(now)
      if (!next.delete(question.id)) next.set(question.id, question)
      return next
    })
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent title="Chọn câu từ ngân hàng" className="h-[720px] w-[760px]">
        <DialogBody>
          <div className="flex flex-wrap items-center gap-3">
            <SearchBox
              value={search.q ?? ''}
              placeholder="Tìm trong câu hỏi…"
              className="sm:w-[220px]"
              onChange={(q) => change({ q: q || undefined })}
            />
            <FilterMenu
              label="Topic"
              options={(topics.data ?? []).map((t) => ({ value: t.id, label: t.name }))}
              value={search.topic}
              onChange={(topic) => change({ topic })}
            />
            <FilterMenu
              label="Độ khó"
              options={optionsOf(DIFFICULTY_LABEL)}
              value={search.difficulty}
              onChange={(difficulty) => change({ difficulty })}
            />
            <FilterMenu
              label="Loại"
              options={optionsOf(TYPE_LABEL)}
              value={search.type}
              onChange={(type) => change({ type })}
            />
          </div>
          <p className="text-[13px] leading-5 text-muted-foreground">
            Chỉ hiện câu Đã duyệt. Câu đã có được đánh dấu và không chọn lại được.
          </p>
          {query.isError && !questions ? (
            <div className="flex flex-col items-start gap-2">
              <p role="alert" className="text-[13px] leading-5 text-destructive">
                {errorMessage(query.error)}
              </p>
              <Button variant="outline" size="s" onClick={() => void query.refetch()}>
                Thử lại
              </Button>
            </div>
          ) : !questions ? (
            <p role="status" className="text-[13px] leading-5 text-muted-foreground">
              Đang tải câu hỏi…
            </p>
          ) : questions.length === 0 ? (
            <p role="status" className="py-10 text-center text-sm text-muted-foreground">
              Không có câu hỏi phù hợp.
            </p>
          ) : (
            <>
              <ul
                aria-label="Câu hỏi"
                className={cn(
                  'divide-y rounded-xl border',
                  query.isPlaceholderData && 'opacity-60',
                )}
              >
                {questions.map((question) => {
                  const why = takenIds.has(question.id) ? 'Đã có' : whyNot(question)
                  return (
                    <li key={question.id}>
                      <label
                        className={cn(
                          'flex cursor-pointer items-start gap-3 px-4 py-3 text-sm leading-[21px]',
                          picked.has(question.id) && 'bg-brand-subtle',
                          why && 'cursor-not-allowed opacity-60',
                        )}
                      >
                        <input
                          type="checkbox"
                          className="mt-0.5 size-[18px] shrink-0 accent-primary"
                          checked={picked.has(question.id)}
                          disabled={why !== null}
                          onChange={() => toggle(question)}
                        />
                        <span className="min-w-0 flex-1">
                          <span className="line-clamp-2 wrap-anywhere">{question.stem}</span>
                          <span className="text-[13px] leading-5 text-muted-foreground">
                            {[
                              TYPE_LABEL[question.type],
                              DIFFICULTY_LABEL[question.difficulty],
                              question.correctPct === null
                                ? 'Chưa có lượt trả lời'
                                : `${shareLabel(question.correctPct)} đúng`,
                            ].join(' · ')}
                          </span>
                        </span>
                        {why ? (
                          <span className="shrink-0 text-xs text-muted-foreground">{why}</span>
                        ) : null}
                      </label>
                    </li>
                  )
                })}
              </ul>
              <Pagination
                page={pager.page}
                pageSize={QUESTIONS_PAGE_SIZE}
                shown={questions.length}
                totalCount={query.data?.totalCount ?? 0}
                unit="câu hỏi"
                busy={query.isPlaceholderData}
                onPrevious={pager.page > 1 ? pager.previous : undefined}
                onNext={nextCursor ? () => pager.next(nextCursor) : undefined}
              />
            </>
          )}
        </DialogBody>
        <DialogFooter>
          <p className="mr-auto self-center text-[13px] leading-5 text-muted-foreground">
            Đã chọn {picked.size} câu · mặc định 1 điểm/câu, sửa được sau
          </p>
          <DialogClose asChild>
            <Button type="button" variant="outline" size="m" className="border-input bg-surface">
              Hủy
            </Button>
          </DialogClose>
          <Button
            type="button"
            size="m"
            disabled={picked.size === 0}
            onClick={() => onPick([...picked.values()])}
          >
            Thêm {picked.size || ''} câu
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
