import { useId, useState, type ReactNode } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'

import { FilterMenu } from '@/components/app/FilterMenu'
import { STICKY_HEAD } from '@/components/app/FramePage'
import { Pagination } from '@/components/app/Pagination'
import { ScrollArea } from '@/components/app/ScrollArea'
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
  questionsParams,
  questionsQuery,
  topicsQuery,
  type Bank,
  type QuestionPlace,
  type QuestionRow,
  type QuestionType,
} from './api'
import { DIFFICULTY_LABEL, optionsOf, shareLabel, TYPE_LABEL } from './format'
import type { QuestionsSearch } from './search'

const PAGE_SIZE = 10

/** The types the server gives for each place. */
const TYPES: Record<QuestionPlace, QuestionType[]> = {
  QUIZ: ['SINGLE', 'MULTI', 'TRUE_FALSE', 'FILL'],
  VIDEO: ['SINGLE', 'MULTI', 'TRUE_FALSE'],
  EXAM: ['SINGLE', 'MULTI', 'TRUE_FALSE', 'FILL', 'SHORT_TEXT'],
}

const HEAD =
  'px-3 py-2.5 text-left text-xs font-medium whitespace-nowrap text-muted-foreground last:pr-5'
const CELL = 'px-3 py-3 align-top text-sm leading-[21px] whitespace-nowrap last:pr-5'

/** "Chọn câu từ ngân hàng" (Figma 337:16203): only approved questions that can be used there and
 * are not there yet. Several at once, or one with `single`. */
export function PickQuestionsDialog({
  bank,
  place,
  takenIds,
  title = 'Chọn câu từ ngân hàng',
  single = false,
  submitText,
  children,
  onPick,
  onClose,
}: {
  bank: Bank
  place: QuestionPlace
  takenIds: string[]
  title?: string
  single?: boolean
  submitText?: string
  /** Under the list: what else to set. */
  children?: ReactNode
  /** The dialog waits for it, and tells when it fails. */
  onPick: (questions: QuestionRow[]) => void | Promise<void>
  onClose: () => void
}) {
  const uid = useId()
  const [search, setSearch] = useState<QuestionsSearch>({ status: 'APPROVED' })
  const [picked, setPicked] = useState<Map<string, QuestionRow>>(new Map())
  const pager = useCursorPager(JSON.stringify(search))
  const query = useQuery(
    questionsQuery(bank, {
      ...questionsParams(search, pager.cursor),
      limit: PAGE_SIZE,
      usableIn: place,
      exclude: takenIds,
    }),
  )
  const topics = useQuery(topicsQuery(bank))
  const pick = useMutation({ mutationFn: async (rows: QuestionRow[]) => onPick(rows) })
  const change = (patch: Partial<QuestionsSearch>) => setSearch((now) => ({ ...now, ...patch }))
  const questions = query.data?.items
  const nextCursor = query.data?.page.nextCursor
  const filtered = Boolean(search.q || search.topic || search.difficulty || search.type)

  function toggle(question: QuestionRow) {
    setPicked((now) => {
      if (single) return new Map([[question.id, question]])
      const next = new Map(now)
      if (!next.delete(question.id)) next.set(question.id, question)
      return next
    })
  }

  return (
    <Dialog open onOpenChange={(open) => !open && !pick.isPending && onClose()}>
      <DialogContent title={title} className="w-[820px]">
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
              options={optionsOf(TYPE_LABEL).filter((o) => TYPES[place].includes(o.value))}
              value={search.type}
              onChange={(type) => change({ type })}
            />
          </div>
          <div className="shrink-0 overflow-hidden rounded-xl border">
            <ScrollArea
              // Another page, other filters: from the top again.
              key={`${pager.page}:${JSON.stringify(search)}`}
              className="h-[min(360px,45dvh)]"
            >
              {query.isError && !questions ? (
                <div className="flex flex-col items-start gap-2 p-5">
                  <p role="alert" className="text-[13px] leading-5 text-destructive">
                    {errorMessage(query.error)}
                  </p>
                  <Button
                    type="button"
                    variant="outline"
                    size="s"
                    onClick={() => void query.refetch()}
                  >
                    Thử lại
                  </Button>
                </div>
              ) : !questions ? (
                <p role="status" className="p-5 text-[13px] leading-5 text-muted-foreground">
                  Đang tải câu hỏi…
                </p>
              ) : questions.length === 0 ? (
                <p role="status" className="px-6 py-16 text-center text-sm text-muted-foreground">
                  {filtered
                    ? 'Không có câu hỏi phù hợp.'
                    : 'Ngân hàng không còn câu Đã duyệt nào thêm được vào đây.'}
                </p>
              ) : (
                <table
                  aria-label="Câu hỏi"
                  aria-busy={query.isPlaceholderData}
                  className={cn('w-full min-w-[620px]', query.isPlaceholderData && 'opacity-60')}
                >
                  <thead className={STICKY_HEAD}>
                    <tr>
                      <th scope="col" className="w-12">
                        <span className="sr-only">Chọn</span>
                      </th>
                      {['Câu hỏi', 'Loại', 'Độ khó', 'Tỉ lệ đúng'].map((head) => (
                        <th key={head} scope="col" className={HEAD}>
                          {head}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {questions.map((question) => (
                      <tr
                        key={question.id}
                        className={cn(
                          'relative border-t',
                          picked.has(question.id) ? 'bg-brand-subtle' : 'hover:bg-muted/50',
                        )}
                      >
                        <td className="py-3 pl-4 align-top">
                          <input
                            id={`${uid}-${question.id}`}
                            type={single ? 'radio' : 'checkbox'}
                            name={`${uid}-question`}
                            className="mt-0.5 block size-[18px] accent-primary"
                            checked={picked.has(question.id)}
                            onChange={() => toggle(question)}
                          />
                        </td>
                        <td className={cn(CELL, 'w-full whitespace-normal')}>
                          {/* The whole row chooses it. */}
                          <label
                            htmlFor={`${uid}-${question.id}`}
                            className="line-clamp-2 cursor-pointer wrap-anywhere after:absolute after:inset-0"
                          >
                            {question.stem}
                          </label>
                        </td>
                        <td className={CELL}>{TYPE_LABEL[question.type]}</td>
                        <td className={CELL}>{DIFFICULTY_LABEL[question.difficulty]}</td>
                        <td className={CELL}>
                          {question.correctPct === null ? '—' : shareLabel(question.correctPct)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </ScrollArea>
            {questions?.length ? (
              <div className="border-t px-4 pb-3 [&>nav]:mt-0 [&>nav]:border-t-0">
                <Pagination
                  page={pager.page}
                  pageSize={PAGE_SIZE}
                  shown={questions.length}
                  totalCount={query.data?.totalCount ?? 0}
                  unit="câu hỏi"
                  busy={query.isPlaceholderData}
                  onPrevious={pager.page > 1 ? pager.previous : undefined}
                  onNext={nextCursor ? () => pager.next(nextCursor) : undefined}
                />
              </div>
            ) : null}
          </div>
          {children}
          {pick.isError ? (
            <p role="alert" className="text-[13px] leading-5 text-destructive">
              {errorMessage(pick.error)}
            </p>
          ) : null}
        </DialogBody>
        <DialogFooter>
          {single ? null : (
            <p className="mr-auto self-center text-[13px] leading-5 text-muted-foreground">
              Đã chọn {picked.size} câu · mặc định 1 điểm/câu, sửa được sau
            </p>
          )}
          <DialogClose asChild>
            <Button
              type="button"
              variant="outline"
              size="m"
              className="border-input bg-surface"
              disabled={pick.isPending}
            >
              Hủy
            </Button>
          </DialogClose>
          <Button
            type="button"
            size="m"
            disabled={picked.size === 0 || pick.isPending}
            onClick={() => pick.mutate([...picked.values()])}
          >
            {submitText ?? `Thêm ${picked.size || ''} câu`}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
