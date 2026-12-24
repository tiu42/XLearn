import { useId, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { FileSpreadsheet, Plus, Tags } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { FramePage, ListFrame } from '@/components/app/FramePage'
import { Pagination } from '@/components/app/Pagination'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { FilterButton, FilterGroup, SearchBox } from '@/components/app/course/Toolbar'
import { Button } from '@/components/ui/button'
import { Select } from '@/components/ui/select'
import { FormField } from '@/features/auth/FormField'
import { useCursorPager } from '@/lib/use-cursor-pager'

import {
  examOnly,
  QUESTIONS_PAGE_SIZE,
  questionsParams,
  questionsQuery,
  topicsQuery,
  type Bank,
} from './api'
import { DIFFICULTY_LABEL, optionsOf, SOURCE_LABEL, TYPE_LABEL, USAGE_LABEL } from './format'
import { ImportDialog } from './ImportDialog'
import { QuestionTable, QuestionTableSkeleton } from './QuestionTable'
import type { QuestionsSearch } from './search'
import { NewQuestionLink, type BankFrame } from './place'
import { courseFrame } from './course-frame'
import { TopicsDialog } from './TopicsDialog'
import { WithCourse } from './WithCourse'

const TABS = [
  { status: undefined, label: 'Tất cả', count: 'all' },
  { status: 'DRAFT', label: 'Nháp', count: 'draft' },
  { status: 'APPROVED', label: 'Đã duyệt', count: 'approved' },
  { status: 'RETIRED', label: 'Ngưng dùng', count: 'retired' },
] as const

/** Behind the one filter button (24/12/2026). */
const NO_FILTERS = {
  topic: undefined,
  type: undefined,
  difficulty: undefined,
  source: undefined,
  usage: undefined,
} satisfies Partial<QuestionsSearch>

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
  const [managingTopics, setManagingTopics] = useState(false)
  const pager = useCursorPager(JSON.stringify(search))
  const query = useQuery(questionsQuery(bank, questionsParams(search, pager.cursor)))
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
  let footer
  if (query.isError && !questions) {
    results = (
      <div className="p-5">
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
      <div className="p-5">
        {filtered ? (
          <EmptyState
            title="Không có câu hỏi phù hợp"
            description="Thử từ khóa khác hoặc bỏ bớt bộ lọc."
            action={
              <Button
                variant="outline"
                size="m"
                className="bg-surface"
                onClick={() => onSearchChange({ ...NO_FILTERS, q: undefined, status: undefined })}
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
      <QuestionTable place={place} questions={questions} stale={query.isPlaceholderData} />
    )
    footer = (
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
    )
  }

  return (
    <FramePage className="min-h-[640px]">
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
      <ListFrame
        label="Danh sách câu hỏi"
        scrollKey={`${pager.page}:${JSON.stringify(search)}`}
        footer={footer}
        toolbar={
          <>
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
            <div className="ml-auto flex flex-wrap items-center gap-3">
              <Button
                variant="outline"
                size="m"
                className="border-input bg-surface"
                onClick={() => setManagingTopics(true)}
              >
                <Tags aria-hidden />
                Quản lý topic
              </Button>
              <Filters bank={bank} search={search} onSearchChange={onSearchChange} />
            </div>
          </>
        }
      >
        {results}
      </ListFrame>
      {importing ? <ImportDialog bank={bank} onClose={() => setImporting(false)} /> : null}
      {managingTopics ? (
        <TopicsDialog
          bank={bank}
          onDeleted={(id) => id === search.topic && onSearchChange({ topic: undefined })}
          onClose={() => setManagingTopics(false)}
        />
      ) : null}
    </FramePage>
  )
}

function Filters({ bank, search, onSearchChange }: Props & { bank: Bank }) {
  const id = useId()
  const topics = useQuery(topicsQuery(bank))
  const { topic, type, difficulty, source, usage } = search
  return (
    <FilterButton
      activeCount={[topic, type, difficulty, source, usage].filter(Boolean).length}
      onClear={() => onSearchChange(NO_FILTERS)}
    >
      <FormField id={id} label="Topic">
        <Select
          // Drawn again once the topics are there, or the chosen one would not show.
          key={topics.data ? 'ready' : 'loading'}
          id={id}
          value={topic ?? ''}
          onChange={(e) => onSearchChange({ topic: e.target.value || undefined })}
        >
          <option value="">Tất cả topic</option>
          {topics.data?.map((t) => (
            <option key={t.id} value={t.id}>
              {t.name} ({t.questionCount})
            </option>
          ))}
        </Select>
      </FormField>
      <FilterGroup
        label="Loại"
        options={optionsOf(TYPE_LABEL)}
        value={type}
        onChange={(next) => onSearchChange({ type: next })}
      />
      <FilterGroup
        label="Độ khó"
        options={optionsOf(DIFFICULTY_LABEL)}
        value={difficulty}
        onChange={(next) => onSearchChange({ difficulty: next })}
      />
      <FilterGroup
        label="Nguồn"
        options={optionsOf(SOURCE_LABEL)}
        value={source}
        onChange={(next) => onSearchChange({ source: next })}
      />
      {examOnly(bank) ? null : (
        <FilterGroup
          label="Phạm vi"
          options={optionsOf(USAGE_LABEL)}
          value={usage}
          onChange={(next) => onSearchChange({ usage: next })}
        />
      )}
    </FilterButton>
  )
}
