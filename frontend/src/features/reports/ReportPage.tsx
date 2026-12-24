import { useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { BellRing, ChevronRight, CircleAlert } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { FilterMenu } from '@/components/app/FilterMenu'
import { ProgressBar } from '@/components/app/course/ProgressBar'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { departmentsQuery, type AuthoringCourse } from '@/features/authoring/api'
import { CourseHeader } from '@/features/authoring/CourseHeader'
import { departmentTree } from '@/features/authoring/departments'
import { LESSON_TYPES } from '@/features/authoring/outline/format'
import { NotifyDialog } from '@/features/learners/NotifyDialog'
import { LEARNER_STATES } from '@/features/learners/states'
import { cn } from '@/lib/utils'

import { courseReportQuery, downloadCourseReport, type CourseReport } from './api'
import { CourseGate } from './CourseGate'
import { ExportButton } from './ExportButton'
import { generatedLabel, pct, videoTime } from './format'
import type { ReportSearch } from './search'

type Props = {
  courseId: string
  search: ReportSearch
  onSearchChange: (patch: Partial<ReportSearch>) => void
}

type Reminder = { department?: { id: string; name: string }; overdue: boolean }

/**
 * Báo cáo of a course (UC-21, redesigned 24/12/2026 in place of Figma 351:19203 and 351:19651).
 * One page, three questions: is the course on track, which departments are behind, what in it
 * needs work. Every figure leads to where something can be done about it.
 */
export function ReportPage(props: Props) {
  return (
    <CourseGate courseId={props.courseId}>
      {(course) => <Report course={course} {...props} />}
    </CourseGate>
  )
}

function Report({ course, courseId, search, onSearchChange }: Props & { course: AuthoringCourse }) {
  const query = useQuery(courseReportQuery(courseId, search))
  const departments = useQuery(departmentsQuery)
  const [reminder, setReminder] = useState<Reminder | null>(null)
  const report = query.data
  // Only a published course has learners to write to.
  const remind = course.status === 'PUBLISHED' ? setReminder : undefined

  return (
    <>
      <CourseHeader course={course}>
        <FilterMenu
          label="Phòng ban"
          options={departmentTree(departments.data ?? []).map((n) => ({
            value: n.department.id,
            label: '– '.repeat(n.depth) + n.department.name,
          }))}
          value={search.department}
          onChange={(department) => onSearchChange({ department })}
        />
        <ExportButton onExport={() => downloadCourseReport(courseId, search)} />
      </CourseHeader>
      {report ? (
        <div
          aria-busy={query.isPlaceholderData}
          className={cn(
            'flex flex-col gap-5',
            query.isPlaceholderData && 'opacity-60 transition-opacity',
          )}
        >
          <Progress courseId={courseId} department={search.department} report={report} />
          {report.learners ? (
            <>
              <Departments
                // Closed again when the filter changes.
                key={search.department ?? ''}
                courseId={courseId}
                lines={report.departments}
                // Links open the learners with a department and those below it, a row has only
                // its own: the same people when nothing is below.
                linkable={(id) => departments.data?.find((d) => d.id === id)?.childCount === 0}
                onRemind={remind}
              />
              <ToFix courseId={courseId} report={report} />
            </>
          ) : null}
        </div>
      ) : query.isError ? (
        <EmptyState
          title="Không tải được báo cáo"
          description="Kiểm tra kết nối mạng rồi thử lại."
          action={
            <Button size="m" onClick={() => void query.refetch()}>
              Thử lại
            </Button>
          }
        />
      ) : (
        <div className="h-96 animate-pulse rounded-2xl bg-subtle" aria-hidden />
      )}
      {reminder ? (
        <NotifyDialog
          courseId={courseId}
          title={reminder.department ? `Nhắc ${reminder.department.name}` : 'Gửi nhắc nhở'}
          department={reminder.department}
          audience={reminder.overdue ? 'OVERDUE' : 'NOT_COMPLETED'}
          draft={{
            title: `Nhắc hoàn thành khóa học “${course.title}”`.slice(0, 200),
            body: 'Bạn chưa hoàn thành khóa học này. Hãy vào học tiếp để hoàn thành đúng yêu cầu.',
          }}
          onClose={() => setReminder(null)}
        />
      ) : null}
    </>
  )
}

function Card({
  title,
  hint,
  action,
  children,
}: {
  title: string
  hint?: string
  action?: ReactNode
  children: ReactNode
}) {
  return (
    <section aria-label={title} className="overflow-hidden rounded-2xl border bg-card">
      <div className="flex flex-wrap items-start justify-between gap-3 px-5 pt-5 pb-4">
        <div>
          <h2 className="text-base leading-6 font-semibold">{title}</h2>
          {hint ? (
            <p className="mt-0.5 text-[13px] leading-5 text-muted-foreground">{hint}</p>
          ) : null}
        </div>
        {action}
      </div>
      {children}
    </section>
  )
}

const Empty = ({ children }: { children: ReactNode }) => (
  <p className="border-t px-5 py-8 text-center text-sm text-muted-foreground">{children}</p>
)

// ---------- Is the course on track?

/** One bar for everyone; each part opens those very people in the learners tab. */
function Progress({
  courseId,
  department,
  report,
}: {
  courseId: string
  department: string | undefined
  report: CourseReport
}) {
  const { learners, states } = report
  const share = (n: number) => pct(learners ? (n * 100) / learners : 0)
  return (
    <Card
      title="Khóa học có đang đúng tiến độ?"
      hint={`${learners} người học · ${generatedLabel(report.generatedAt)}`}
    >
      {learners ? (
        <div className="px-5 pb-4">
          <div aria-hidden className="flex h-3.5 gap-0.5 overflow-hidden rounded">
            {LEARNER_STATES.filter((s) => states[s.count]).map((s) => (
              <div
                key={s.state}
                title={`${s.label}: ${states[s.count]} người (${share(states[s.count])})`}
                className={cn('min-w-1', s.fill)}
                style={{ flexGrow: states[s.count], flexBasis: 0 }}
              />
            ))}
          </div>
          <ul className="mt-3 -ml-3 grid grid-cols-2 gap-1 lg:grid-cols-4">
            {LEARNER_STATES.map((s) => (
              <li key={s.state}>
                <Link
                  to="/teach/courses/$courseId/learners"
                  params={{ courseId }}
                  search={{ state: s.state, department }}
                  className="group block rounded-xl px-3 py-2 outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50"
                >
                  <span className="flex items-center gap-2 text-sm leading-[21px] text-text-secondary">
                    <span aria-hidden className={cn('size-2.5 rounded-[3px]', s.fill)} />
                    {s.label}
                    <ChevronRight
                      aria-hidden
                      className="size-3.5 opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100"
                    />
                  </span>
                  <span className="mt-0.5 block text-xl leading-7 font-semibold">
                    {states[s.count]}{' '}
                    <span className="ml-1 text-[13px] font-normal text-muted-foreground">
                      {share(states[s.count])}
                    </span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <Empty>
          {department ? 'Phòng ban này chưa có ai học khóa này.' : 'Khóa chưa có người học.'}
        </Empty>
      )}
    </Card>
  )
}

// ---------- Which departments are behind?

const DEPARTMENTS_SHOWN = 5
const HEAD = 'px-3 py-2.5 text-left text-xs font-medium text-muted-foreground first:pl-5 last:pr-5'
const CELL = 'px-3 py-2.5 align-middle text-sm leading-[21px] first:pl-5 last:pr-5'

function Departments({
  courseId,
  lines,
  linkable,
  onRemind,
}: {
  courseId: string
  lines: CourseReport['departments']
  linkable: (departmentId: string) => boolean
  onRemind?: (reminder: Reminder) => void
}) {
  const [all, setAll] = useState(false)
  const shown = all ? lines : lines.slice(0, DEPARTMENTS_SHOWN)
  return (
    <Card title="Phòng ban nào đang chậm?" hint="Tỉ lệ hoàn thành thấp nhất xếp trước.">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[680px]">
          <thead className="bg-subtle">
            <tr>
              <th className={HEAD}>Phòng ban</th>
              <th className={cn(HEAD, 'w-[110px] text-right')}>Người học</th>
              <th className={cn(HEAD, 'w-[260px] pl-8')}>Hoàn thành</th>
              <th className={cn(HEAD, 'w-[100px] text-right')}>Quá hạn</th>
              <th className={cn(HEAD, 'w-[120px]')}>
                <span className="sr-only">Thao tác</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {shown.map((line) => {
              const { departmentId: id } = line
              const name = line.name ?? 'Chưa có phòng ban'
              return (
                <tr key={id ?? 'none'} className="border-t">
                  <td className={cn(CELL, 'font-semibold')}>
                    {id && linkable(id) ? (
                      <Link
                        to="/teach/courses/$courseId/learners"
                        params={{ courseId }}
                        search={{ department: id }}
                        className="rounded-sm outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
                      >
                        {name}
                      </Link>
                    ) : (
                      name
                    )}
                  </td>
                  <td className={cn(CELL, 'text-right tabular-nums')}>{line.learners}</td>
                  <td className={cn(CELL, 'pl-8')}>
                    <ProgressBar
                      label={`Tỉ lệ hoàn thành của ${name}`}
                      pct={line.completedPct}
                      tone="success"
                    />
                  </td>
                  <td
                    className={cn(
                      CELL,
                      'text-right tabular-nums',
                      line.overdue ? 'font-semibold text-primary-700' : 'text-muted-foreground',
                    )}
                  >
                    {line.overdue}
                  </td>
                  <td className={cn(CELL, 'h-[60px] text-right')}>
                    {onRemind && id && line.completed < line.learners ? (
                      <Button
                        variant="outline"
                        size="s"
                        className="border-input bg-surface"
                        aria-label={`Nhắc ${name}`}
                        onClick={() =>
                          onRemind({ department: { id, name }, overdue: line.overdue > 0 })
                        }
                      >
                        <BellRing aria-hidden />
                        Nhắc
                      </Button>
                    ) : null}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      {lines.length > DEPARTMENTS_SHOWN ? (
        <div className="border-t px-5 py-2.5 text-center">
          <Button variant="ghost" size="s" aria-expanded={all} onClick={() => setAll(!all)}>
            {all ? 'Thu gọn' : `Xem tất cả ${lines.length} phòng ban`}
          </Button>
        </div>
      ) : null}
    </Card>
  )
}

// ---------- What in the course needs work?

const ROW =
  'flex items-center gap-4 border-t px-5 py-3 outline-none hover:bg-muted/50 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset'

function ToFix({ courseId, report }: { courseId: string; report: CourseReport }) {
  const { stuckLessons, questions, warnings } = report
  return (
    <>
      {warnings.map((w) => (
        <Alert key={w.lessonId} variant="warning" dismissible>
          <CircleAlert />
          <AlertDescription className="flex flex-wrap items-center justify-between gap-3 text-[13px] leading-5">
            <span>
              Quiz “{w.title}” có {w.attempts} lượt làm bị rút thiếu câu: chủ đề không còn đủ câu
              hỏi đã duyệt.
            </span>
            <Button asChild size="s" variant="outline" className="bg-surface">
              <Link to="/teach/courses/$courseId/questions" params={{ courseId }}>
                Mở ngân hàng câu hỏi
              </Link>
            </Button>
          </AlertDescription>
        </Alert>
      ))}
      <div className="grid items-start gap-5 xl:grid-cols-2">
        <Card
          title="Người học dừng lại ở bài nào?"
          hint="Bài bắt buộc tiếp theo của người đã bắt đầu mà chưa hoàn thành."
        >
          {stuckLessons.length ? (
            <ul>
              {stuckLessons.map((lesson) => {
                const { Icon, label } = LESSON_TYPES[lesson.type]
                return (
                  <li key={lesson.lessonId}>
                    <Link
                      to="/teach/lessons/$lessonId/edit"
                      params={{ lessonId: lesson.lessonId }}
                      className={ROW}
                    >
                      <Icon aria-hidden className="size-[18px] shrink-0 text-muted-foreground" />
                      <span className="min-w-0 flex-1 text-sm leading-[21px]">
                        <span className="line-clamp-2 font-semibold">{lesson.title}</span>
                        <span className="text-[13px] leading-5 text-muted-foreground">{label}</span>
                      </span>
                      <span className="shrink-0 text-sm font-semibold">
                        {lesson.learners} người
                      </span>
                      <ChevronRight aria-hidden className="size-4 shrink-0 text-muted-foreground" />
                    </Link>
                  </li>
                )
              })}
            </ul>
          ) : (
            <Empty>Không có ai đang dừng giữa chừng.</Empty>
          )}
        </Card>
        <Card
          title="Câu hỏi nào bị sai nhiều?"
          hint="Trong quiz và giữa video, từ 5 lượt trả lời trở lên."
        >
          {questions.length ? (
            <ul>
              {questions.map((q) => (
                <li key={`${q.questionId}-${q.lessonId}-${q.atMs ?? ''}`}>
                  <Link
                    to="/teach/courses/$courseId/questions/$questionId"
                    params={{ courseId, questionId: q.questionId }}
                    className={ROW}
                  >
                    <span className="min-w-0 flex-1 text-sm leading-[21px]">
                      <span className="line-clamp-2 font-semibold">{q.stem}</span>
                      <span className="line-clamp-1 text-[13px] leading-5 text-muted-foreground">
                        {q.lessonTitle}
                        {q.atMs === null ? null : ` · phút ${videoTime(q.atMs)}`}
                      </span>
                    </span>
                    <span className="shrink-0 text-right text-sm font-semibold">
                      {pct(q.wrongPct)} sai
                      <span className="block text-[13px] leading-5 font-normal text-muted-foreground">
                        {q.answers} lượt
                      </span>
                    </span>
                    <ChevronRight aria-hidden className="size-4 shrink-0 text-muted-foreground" />
                  </Link>
                </li>
              ))}
            </ul>
          ) : (
            <Empty>Chưa có câu nào đủ lượt trả lời và bị sai.</Empty>
          )}
        </Card>
      </div>
    </>
  )
}
