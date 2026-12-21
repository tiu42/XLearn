import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { FileSpreadsheet, Plus } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { FilterMenu } from '@/components/app/FilterMenu'
import { Pagination } from '@/components/app/Pagination'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { SearchBox } from '@/components/app/course/Toolbar'
import { Button } from '@/components/ui/button'
import type { AuthoringCourse } from '@/features/authoring/api'
import { CourseHeader } from '@/features/authoring/CourseHeader'
import { CourseTabs } from '@/features/authoring/CourseTabs'
import { useCursorPager } from '@/lib/use-cursor-pager'

import { QUESTIONS_PAGE_SIZE, questionsParams, questionsQuery, topicsQuery } from './api'
import { DIFFICULTY_LABEL, optionsOf, SOURCE_LABEL, TYPE_LABEL, USAGE_LABEL } from './format'
import { ImportDialog } from './ImportDialog'
import { QuestionTable, QuestionTableSkeleton } from './QuestionTable'
import type { QuestionsSearch } from './search'
import { TopicPanel } from './TopicPanel'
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
  courseId: string
  search: QuestionsSearch
  onSearchChange: (patch: Partial<QuestionsSearch>) => void
}

/** Ngân hàng câu hỏi of a course (UC-19). Figma 341:16864. */
export function QuestionBankPage(props: Props) {
  return (
    <WithCourse courseId={props.courseId}>
      {(course) => <Bank {...props} course={course} />}
    </WithCourse>
  )
}

function Bank({ course, courseId, search, onSearchChange }: Props & { course: AuthoringCourse }) {
  const [importing, setImporting] = useState(false)
  const pager = useCursorPager(JSON.stringify(search))
  const query = useQuery(questionsQuery(courseId, questionsParams(search, pager.cursor)))
  const topics = useQuery(topicsQuery(courseId))
  const questions = query.data?.items
  const filtered = Object.values(search).some(Boolean)
  const addButton = (
    <Button asChild size="m">
      <Link to="/teach/courses/$courseId/questions/new" params={{ courseId }}>
        <Plus aria-hidden />
        Thêm câu hỏi
      </Link>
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
            title="Khóa chưa có câu hỏi"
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
        <QuestionTable courseId={courseId} questions={questions} stale={query.isPlaceholderData} />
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
      <CourseHeader course={course}>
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
      </CourseHeader>
      <CourseTabs courseId={courseId} learnerCount={course.learnerCount} />
      <div className="grid items-start gap-5 xl:grid-cols-[250px_minmax(0,1fr)]">
        <TopicPanel
          courseId={courseId}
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
              <FilterMenu
                label="Phạm vi"
                options={optionsOf(USAGE_LABEL)}
                value={search.usage}
                onChange={(usage) => onSearchChange({ usage })}
              />
            </div>
          </div>
          {results}
        </section>
      </div>
      {importing ? <ImportDialog courseId={courseId} onClose={() => setImporting(false)} /> : null}
    </>
  )
}
