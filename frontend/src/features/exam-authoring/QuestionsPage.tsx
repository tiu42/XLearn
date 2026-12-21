import { useState, type FormEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowDown, ArrowUp, Plus, X } from 'lucide-react'

import { Pill } from '@/components/app/course/Pill'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { authoringCoursesQuery } from '@/features/authoring/api'
import { FormCard } from '@/features/authoring/CourseForm'
import { LeaveGuard } from '@/features/authoring/LeaveGuard'
import { SaveFailedToast } from '@/features/authoring/SaveFailedToast'
import { useSaveFailure } from '@/features/authoring/use-save-failure'
import { formatPoints } from '@/features/exam/format'
import type { QuestionRow } from '@/features/question-bank/api'
import { DIFFICULTY_LABEL, TYPE_LABEL } from '@/features/question-bank/format'
import { NewQuestionDialog } from '@/features/question-bank/NewQuestionDialog'
import { PickQuestionsDialog } from '@/features/question-bank/PickQuestionsDialog'

import { questionSourcesQuery, useSaveExam } from './api'
import { examError, isConflict, isLocked } from './errors'
import { ConflictNotice, ExamHeader, ExamPage, LockedNotice, type ExamPageProps } from './ExamPage'
import {
  availableFor,
  checkPaper,
  isSamePaper,
  newRule,
  toPaper,
  toQuestionsInput,
  totalsOf,
  type FixedDraft,
  type Paper,
  type RuleDraft,
} from './paper'

/** SCR-I11, tab "Câu hỏi" (UC-20 step 3). Figma 349:19562, without the sample paper. */
export function QuestionsPage({ examId }: { examId: string }) {
  return (
    <ExamPage examId={examId}>{(props) => <Editor key={props.etag} {...props} />}</ExamPage>
  )
}

const whyNot = ({ usage }: QuestionRow) => (usage === 'PRACTICE' ? 'Chỉ dùng cho luyện tập' : null)

type Adding = { how: 'bank' | 'new'; courseId: string; courseTitle: string }

function Editor({ exam, etag, reload, notice, setNotice }: ExamPageProps) {
  const save = useSaveExam(exam.id)
  const sources = useQuery(questionSourcesQuery(exam.id))
  const [saved] = useState(() => toPaper(exam))
  const [paper, setPaper] = useState<Paper>(saved)
  const [adding, setAdding] = useState<Adding | null>(null)
  const { failure, clear, showError } = useSaveFailure()
  const [problems, setProblems] = useState<string[]>([])
  const locked = isLocked(exam)
  const isDirty = !isSamePaper(paper, saved)
  const totals = totalsOf(paper)
  const usable = (sources.data ?? []).some((course) => course.topics.length > 0)

  const setFixed = (fixed: FixedDraft[]) => setPaper({ ...paper, fixed })
  const setRules = (rules: RuleDraft[]) => setPaper({ ...paper, rules })

  function move(index: number, by: 1 | -1) {
    const next = [...paper.fixed]
    const [row] = next.splice(index, 1)
    next.splice(index + by, 0, row)
    setFixed(next)
  }

  function add(rows: Omit<FixedDraft, 'points'>[]) {
    setFixed([...paper.fixed, ...rows.map((row) => ({ ...row, points: '1' }))])
    setAdding(null)
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    setNotice(null)
    clear()
    const found = checkPaper(paper)
    setProblems(found)
    if (found.length) return window.scrollTo({ top: 0 })
    try {
      await save.mutateAsync({ questions: toQuestionsInput(paper), etag })
      setNotice('Đã lưu đề thi.')
    } catch (error) {
      if (isConflict(error)) return window.scrollTo({ top: 0 })
      showError(error as Error, examError(error))
    }
  }

  return (
    <form noValidate onSubmit={(event) => void submit(event)}>
      <SaveFailedToast failure={failure} title="Chưa lưu được đề thi" onClose={clear} />
      <LeaveGuard isDirty={() => isDirty} of="đề thi" />
      <ExamHeader exam={exam} notice={notice} setNotice={setNotice} isDirty={isDirty}>
        <Button type="submit" size="m" disabled={locked || save.isPending || !isDirty}>
          {save.isPending ? 'Đang lưu…' : 'Lưu thay đổi'}
        </Button>
      </ExamHeader>
      <ConflictNotice error={save.error} reload={reload} />
      <LockedNotice exam={exam} />
      {problems.length ? (
        <ul role="alert" className="mb-5 text-[13px] leading-5 text-destructive">
          {problems.map((problem) => (
            <li key={problem}>{problem}</li>
          ))}
        </ul>
      ) : null}
      <p className="mb-4 text-sm font-semibold" aria-live="polite">
        {totals.questions} câu · {formatPoints(totals.points)} điểm
        <span className="ml-2 font-normal text-muted-foreground">
          Điểm đạt: {formatPoints((totals.points * exam.passScorePct) / 100)} (
          {formatPoints(exam.passScorePct)}%)
        </span>
      </p>

      <div className="flex flex-col gap-5">
        <FormCard
          title="Câu cố định"
          hint="Mọi thí sinh đều gặp các câu này."
          action={
            locked ? null : (
              <AddQuestions exam={exam} onChoose={setAdding} />
            )
          }
        >
          {paper.fixed.length === 0 ? (
            <Nothing>Chưa có câu cố định.</Nothing>
          ) : (
            <ol className="divide-y overflow-hidden rounded-xl border">
              {paper.fixed.map((row, index) => (
                <li key={row.questionId} className="flex items-center gap-3 bg-card px-4 py-3">
                  <span className="w-6 shrink-0 text-sm font-semibold text-muted-foreground">
                    {index + 1}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="line-clamp-3 text-sm leading-[21px] wrap-anywhere">{row.stem}</p>
                    <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                      <Pill>{TYPE_LABEL[row.type]}</Pill>
                      {DIFFICULTY_LABEL[row.difficulty]}
                      {exam.course ? null : ` · ${row.courseTitle}`}
                      {row.usable ? null : <Pill tone="brand">Đã ngưng dùng</Pill>}
                    </p>
                  </div>
                  <PointsInput
                    label={`Điểm câu ${index + 1}`}
                    value={row.points}
                    disabled={locked}
                    onChange={(points) =>
                      setFixed(paper.fixed.map((r) => (r === row ? { ...r, points } : r)))
                    }
                  />
                  {locked ? null : (
                    <div className="flex shrink-0">
                      <IconButton
                        label={`Chuyển câu ${index + 1} lên`}
                        disabled={index === 0}
                        onClick={() => move(index, -1)}
                      >
                        <ArrowUp aria-hidden />
                      </IconButton>
                      <IconButton
                        label={`Chuyển câu ${index + 1} xuống`}
                        disabled={index === paper.fixed.length - 1}
                        onClick={() => move(index, 1)}
                      >
                        <ArrowDown aria-hidden />
                      </IconButton>
                      <IconButton
                        label={`Bỏ câu ${index + 1}`}
                        onClick={() => setFixed(paper.fixed.filter((r) => r !== row))}
                      >
                        <X aria-hidden />
                      </IconButton>
                    </div>
                  )}
                </li>
              ))}
            </ol>
          )}
        </FormCard>

        <FormCard
          title="Câu ngẫu nhiên"
          hint="Mỗi lượt làm, hệ thống bốc số câu dưới đây theo topic và độ khó. Chỉ bốc câu Đã duyệt, dùng được cho kỳ thi và chưa có ở phần cố định."
          action={
            locked ? null : (
              <Button
                type="button"
                variant="outline"
                size="s"
                className="border-input bg-surface"
                disabled={!usable}
                onClick={() => setRules([...paper.rules, newRule()])}
              >
                <Plus aria-hidden />
                Thêm quy tắc
              </Button>
            )
          }
        >
          {sources.isError ? (
            <p role="alert" className="text-[13px] leading-5 text-destructive">
              Không tải được danh sách topic.{' '}
              <button
                type="button"
                className="font-semibold underline"
                onClick={() => void sources.refetch()}
              >
                Thử lại
              </button>
            </p>
          ) : null}
          {paper.rules.length === 0 ? (
            <Nothing>
              {sources.data && !usable
                ? 'Ngân hàng chưa có topic nào có câu Đã duyệt dùng cho kỳ thi.'
                : 'Chưa có quy tắc bốc câu.'}
            </Nothing>
          ) : (
            <div className="overflow-x-auto rounded-xl border">
              <table className="w-full min-w-[820px] text-sm">
                <thead className="bg-subtle text-left text-xs text-muted-foreground">
                  <tr>
                    {['Topic', 'Độ khó', 'Số câu', 'Sẵn có', 'Điểm/câu', 'Kiểm tra'].map((head) => (
                      <th key={head} className="px-3 py-2.5 font-medium">
                        {head}
                      </th>
                    ))}
                    <th className="w-12">
                      <span className="sr-only">Bỏ</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {paper.rules.map((rule, index) => (
                    <RuleRow
                      key={rule.key}
                      rule={rule}
                      n={index + 1}
                      // As worked out by the server while nothing has changed; else what the bank has.
                      saved={isDirty ? undefined : exam.rules[index]}
                      sources={sources.data ?? []}
                      disabled={locked}
                      onChange={(change) =>
                        setRules(
                          paper.rules.map((r) => (r.key === rule.key ? { ...r, ...change } : r)),
                        )
                      }
                      onRemove={() => setRules(paper.rules.filter((r) => r.key !== rule.key))}
                    />
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </FormCard>
      </div>

      {adding?.how === 'bank' ? (
        <PickQuestionsDialog
          courseId={adding.courseId}
          takenIds={new Set(paper.fixed.map((row) => row.questionId))}
          whyNot={whyNot}
          onPick={(rows) =>
            add(
              rows.map((row) => ({
                questionId: row.id,
                stem: row.stem,
                type: row.type,
                difficulty: row.difficulty,
                courseTitle: adding.courseTitle,
                usable: true,
              })),
            )
          }
          onClose={() => setAdding(null)}
        />
      ) : adding ? (
        <NewQuestionDialog
          courseId={adding.courseId}
          types={['SINGLE', 'MULTI', 'TRUE_FALSE', 'FILL', 'SHORT_TEXT']}
          usage="EXAM"
          onCreated={(question) => {
            void sources.refetch()
            add([
              {
                questionId: question.id,
                stem: question.stem,
                type: question.type,
                difficulty: question.difficulty,
                courseTitle: adding.courseTitle,
                usable: true,
              },
            ])
          }}
          onClose={() => setAdding(null)}
        />
      ) : null}
    </form>
  )
}

const Nothing = ({ children }: { children: string }) => (
  <p className="rounded-xl border border-dashed px-6 py-8 text-center text-sm text-muted-foreground">
    {children}
  </p>
)

/** A course's exam takes its own bank; one on its own any course its manager teaches. */
function AddQuestions({
  exam,
  onChoose,
}: {
  exam: ExamPageProps['exam']
  onChoose: (adding: Adding) => void
}) {
  const courses = useQuery({
    ...authoringCoursesQuery({ limit: 100 }),
    enabled: exam.course === null,
  })
  const [courseId, setCourseId] = useState('')
  const course =
    exam.course ?? courses.data?.items.find((c) => c.id === (courseId || courses.data.items[0]?.id))

  return (
    <div className="flex flex-wrap items-center justify-end gap-2">
      {exam.course ? null : (
        <Select
          aria-label="Ngân hàng của khóa"
          className="h-9 w-56"
          value={course?.id ?? ''}
          onChange={(event) => setCourseId(event.target.value)}
        >
          {courses.data?.items.map((c) => (
            <option key={c.id} value={c.id}>
              {c.title}
            </option>
          ))}
        </Select>
      )}
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            type="button"
            variant="outline"
            size="s"
            className="border-input bg-surface"
            disabled={!course}
          >
            <Plus aria-hidden />
            Thêm câu
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-72">
          {(
            [
              ['bank', 'Từ ngân hàng', 'Chọn câu Đã duyệt'],
              ['new', 'Câu mới', 'Soạn câu và lưu vào ngân hàng của khóa'],
            ] as const
          ).map(([how, title, description]) => (
            <DropdownMenuItem
              key={how}
              className="flex-col items-start gap-0 px-3 py-2"
              onSelect={() =>
                course && onChoose({ how, courseId: course.id, courseTitle: course.title })
              }
            >
              <span className="text-sm font-semibold">{title}</span>
              <span className="text-[13px] text-muted-foreground">{description}</span>
            </DropdownMenuItem>
          ))}
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  )
}

function RuleRow({
  rule,
  n,
  saved,
  sources,
  disabled,
  onChange,
  onRemove,
}: {
  rule: RuleDraft
  n: number
  saved: ExamPageProps['exam']['rules'][number] | undefined
  sources: Parameters<typeof availableFor>[1]
  disabled: boolean
  onChange: (change: Partial<RuleDraft>) => void
  onRemove: () => void
}) {
  const available = saved ? saved.available : availableFor(rule, sources)
  const missing = available === null ? 0 : Math.max(0, (Number(rule.count) || 0) - available)
  const known = sources.some((course) => course.topics.some((topic) => topic.id === rule.topicId))
  const cell = 'px-3 py-2.5'
  return (
    <tr className="border-t">
      <td className={cell}>
        <Select
          aria-label={`Topic của quy tắc ${n}`}
          className="h-9 min-w-52"
          value={rule.topicId}
          disabled={disabled}
          onChange={(event) => onChange({ topicId: event.target.value })}
        >
          <option value="">Chọn topic</option>
          {rule.topicId && !known ? <option value={rule.topicId}>{rule.topicName}</option> : null}
          {sources.map((course) => (
            <optgroup key={course.courseId} label={course.courseTitle}>
              {course.topics.map((topic) => (
                <option key={topic.id} value={topic.id}>
                  {topic.name}
                </option>
              ))}
            </optgroup>
          ))}
        </Select>
      </td>
      <td className={cell}>
        <Select
          aria-label={`Độ khó của quy tắc ${n}`}
          className="h-9 min-w-32"
          value={rule.difficulty}
          disabled={disabled}
          onChange={(event) =>
            onChange({ difficulty: event.target.value as RuleDraft['difficulty'] })
          }
        >
          <option value="">Bất kỳ</option>
          {Object.entries(DIFFICULTY_LABEL).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </Select>
      </td>
      <td className={cell}>
        <Input
          aria-label={`Số câu của quy tắc ${n}`}
          className="h-9 w-16 text-right"
          inputMode="numeric"
          value={rule.count}
          disabled={disabled}
          onChange={(event) => onChange({ count: event.target.value.trim() })}
        />
      </td>
      <td className={cell}>{available ?? '—'}</td>
      <td className={cell}>
        <PointsInput
          label={`Điểm mỗi câu của quy tắc ${n}`}
          value={rule.points}
          disabled={disabled}
          onChange={(points) => onChange({ points })}
        />
      </td>
      <td className={cell}>
        {available === null ? null : missing > 0 ? (
          <Pill tone="brand">Thiếu {missing} câu</Pill>
        ) : (
          <Pill tone="success">Đủ</Pill>
        )}
      </td>
      <td className="pr-2">
        {disabled ? null : (
          <IconButton label={`Bỏ quy tắc ${n}`} onClick={onRemove}>
            <X aria-hidden />
          </IconButton>
        )}
      </td>
    </tr>
  )
}

function PointsInput({
  label,
  value,
  disabled,
  onChange,
}: {
  label: string
  value: string
  disabled: boolean
  onChange: (value: string) => void
}) {
  return (
    <Input
      className="h-9 w-20 shrink-0 text-right"
      inputMode="decimal"
      aria-label={label}
      value={value}
      disabled={disabled}
      onChange={(event) => onChange(event.target.value)}
    />
  )
}

function IconButton({
  label,
  ...props
}: Omit<React.ComponentProps<typeof Button>, 'variant' | 'size'> & { label: string }) {
  return <Button type="button" variant="ghost" size="icon" aria-label={label} {...props} />
}
