import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { FileSpreadsheet, Plus } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { FilterMenu } from '@/components/app/FilterMenu'
import { Pagination } from '@/components/app/Pagination'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { SearchBox } from '@/components/app/course/Toolbar'
import { Button } from '@/components/ui/button'
import { useCursorPager } from '@/lib/use-cursor-pager'

import { examOnly, QUESTIONS_PAGE_SIZE, questionsParams, questionsQuery, topicsQuery } from './api'
import { DIFFICULTY_LABEL, optionsOf, SOURCE_LABEL, TYPE_LABEL, USAGE_LABEL } from './format'
import { ImportDialog } from './ImportDialog'
import { QuestionTable, QuestionTableSkeleton } from './QuestionTable'
import type { QuestionsSearch } from './search'
import { NewQuestionLink, type BankFrame } from './place'
import { TopicPanel } from './TopicPanel'
import { courseFrame } from './course-frame'
import { WithCourse } from './WithCourse'

const TABS = [
  { status: undefined, label: 'Tất cả', count: 'all' },
  { status: 'DRAFT', label: 'Nháp', count: 'draft' },
  { status: 'APPROVED', label: 'Đã duyệt', count: 'approved' },
  { status: 'RETIRED', label: 'Ngưng dùng', count: 'retired' },
] as const

const NO_FILTERS: Partial<QuestionsSearch> = {
  q: undefined,
  topic: undefined,
  type: undefined,
  difficulty: undefined,
  status: undefined,
  source: undefined,
  usage: undefined,
}

type Props = {
  search: QuestionsSearch
  onSearchChange: (patch: Partial<QuestionsSearch>) => void
}

/** Ngân hàng câu hỏi of a course (UC-19). Figma 341:16864. */
export function QuestionBankPage(props: Props & { courseId: string }) {
  return (
    <WithCourse courseId={props.courseId}>
      {(course) => <BankList {...props} frame={courseFrame(course)} />}
    </WithCourse>
  )
}

/** The questions of a bank, in the pages of a course or of an exam. */
export function BankList({ frame, search, onSearchChange }: Props & { frame: BankFrame }) {
  const { bank, place } = frame
  const [importing, setImporting] = useState(false)
  const pager = useCursorPager(JSON.stringify(search))
  const query = useQuery(questionsQuery(bank, questionsParams(search, pager.cursor)))
  const topics = useQuery(topicsQuery(bank))
  const questions = query.data?.items
  const filtered = Object.values(search).some(Boolean)
  const addButton = (
    <Button asChild size="m">
      <NewQuestionLink place={place}>
        <Plus aria-hidden />
        Thêm câu hỏi
      </NewQuestionLink>
    </Button>
  )

  let results
  if (query.isError && !questions) {
    results = (
      <div className="border-t p-5">
        <EmptyState
          title="Không tải được câu hỏi"
          description="Kiểm tra kết nối mạng rồi thử lại."
          action={
            <Button size="m" onClick={() => void query.refetch()}>
              Thử lại
            </Button>
          }
        />
      </div>
    )
  } else if (!questions) {
    results = <QuestionTableSkeleton />
  } else if (questions.length === 0 && pager.page === 1) {
    results = (
      <div className="border-t p-5">
        {filtered ? (
          <EmptyState
            title="Không có câu hỏi phù hợp"
            description="Thử từ khóa khác hoặc bỏ bớt bộ lọc."
            action={
              <Button
                variant="outline"
                size="m"
                className="bg-surface"
                onClick={() => onSearchChange(NO_FILTERS)}
              >
                Xóa bộ lọc
              </Button>
            }
          />
        ) : (
          <EmptyState
            title="Ngân hàng chưa có câu hỏi"
            description="Soạn từng câu hoặc nhập nhiều câu từ tệp Excel, CSV."
            action={addButton}
          />
        )}
      </div>
    )
  } else {
    const nextCursor = query.data?.page.nextCursor
    results = (
      <>
        <QuestionTable place={place} questions={questions} stale={query.isPlaceholderData} />
        <div className="border-t px-5 pb-4 [&>nav]:mt-0 [&>nav]:border-t-0">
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
        </div>
      </>
    )
  }

  return (
    <>
      {frame.header(
        <>
          <Button
            variant="outline"
            size="m"
            className="border-input bg-surface"
            onClick={() => setImporting(true)}
          >
            <FileSpreadsheet aria-hidden />
            Nhập Excel / CSV
          </Button>
          {addButton}
        </>,
      )}
      {frame.note}
      <div className="grid items-start gap-5 xl:grid-cols-[250px_minmax(0,1fr)]">
        <TopicPanel
          bank={bank}
          topics={topics.data ?? []}
          value={search.topic}
          onChange={(topic) => onSearchChange({ topic })}
        />
        <section
          aria-label="Danh sách câu hỏi"
          className="overflow-hidden rounded-2xl border bg-card"
        >
          <div className="flex flex-wrap items-center gap-3 px-5 py-4">
            <SearchBox
              value={search.q ?? ''}
              placeholder="Tìm trong câu hỏi…"
              className="sm:w-[240px]"
              onChange={(q) => onSearchChange({ q: q || undefined })}
            />
            <SegmentedControl
              label="Trạng thái câu hỏi"
              options={TABS.map((tab) => ({
                value: tab.status,
                label: tab.label,
                content: (
                  <>
                    {tab.label}
                    <span className="text-xs font-medium text-muted-foreground">
                      {query.data?.counts[tab.count]}
                    </span>
                  </>
                ),
              }))}
              value={search.status}
              onChange={(status) => onSearchChange({ status })}
              itemClassName="gap-2 px-3 text-sm font-medium aria-pressed:font-semibold"
            />
            <div className="flex flex-wrap gap-3">
              <FilterMenu
                label="Loại"
                options={optionsOf(TYPE_LABEL)}
                value={search.type}
                onChange={(type) => onSearchChange({ type })}
              />
              <FilterMenu
                label="Độ khó"
                options={optionsOf(DIFFICULTY_LABEL)}
                value={search.difficulty}
                onChange={(difficulty) => onSearchChange({ difficulty })}
              />
              <FilterMenu
                label="Nguồn"
                options={optionsOf(SOURCE_LABEL)}
                value={search.source}
                onChange={(source) => onSearchChange({ source })}
              />
              {examOnly(bank) ? null : (
                <FilterMenu
                  label="Phạm vi"
                  options={optionsOf(USAGE_LABEL)}
                  value={search.usage}
                  onChange={(usage) => onSearchChange({ usage })}
                />
              )}
            </div>
          </div>
          {results}
        </section>
      </div>
      {importing ? <ImportDialog bank={bank} onClose={() => setImporting(false)} /> : null}
    </>
  )
}
