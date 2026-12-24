import { useId, useState, type FormEvent, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { Check, CircleAlert, CircleCheck } from 'lucide-react'

import { Breadcrumb } from '@/components/app/Breadcrumb'
import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { Pill } from '@/components/app/course/Pill'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Select } from '@/components/ui/select'
import { FormField } from '@/features/auth/FormField'
import { updatedLabel } from '@/features/authoring/format'
import { LeaveGuard } from '@/features/authoring/LeaveGuard'
import { SaveFailedToast } from '@/features/authoring/SaveFailedToast'
import { useSaveFailure } from '@/features/authoring/use-save-failure'
import { ContentSkeleton, LoadFailed } from '@/features/lesson/LessonStates'
import { ApiError } from '@/lib/problem'
import { cn } from '@/lib/utils'

import {
  bankOf,
  examOnly,
  questionQuery,
  topicsQuery,
  useCreateQuestion,
  useSaveQuestion,
  useSetStatus,
  versionsQuery,
  type Bank,
  type Difficulty,
  type LoadedQuestion,
  type QuestionContent,
  type QuestionDetail,
  type QuestionPatch,
  type QuestionType,
  type Usage,
} from './api'
import { BLANK, check, hasOptions, trimmed, withType, type ContentErrors } from './content'
import { ContentFields } from './ContentFields'
import {
  DIFFICULTY_LABEL,
  letterOf,
  optionsOf,
  QUESTION_STATUS_LABEL,
  QUESTION_STATUS_TONE,
  shareLabel,
  SOURCE_LABEL,
  TYPE_LABEL,
  USAGE_LABEL,
} from './format'
import { ListLink, type BankFrame } from './place'
import { useBackToList } from './use-back-to-list'
import { courseFrame } from './course-frame'
import { WithCourse } from './WithCourse'

const CARD = 'flex flex-col gap-4 rounded-2xl border bg-card p-5'
const CARD_TITLE = 'text-base leading-6 font-semibold'

const isConflict = (error: Error | null) =>
  error instanceof ApiError && error.code === 'PRECONDITION_FAILED'

const asFieldErrors = (errors: ContentErrors) =>
  Object.fromEntries(
    Object.entries(errors).map(([field, message]) => [field, { type: 'check', message }]),
  )

/** A new question of the course (UC-19 step 3). */
export function NewQuestionPage({ courseId }: { courseId: string }) {
  return (
    <WithCourse courseId={courseId}>
      {(course) => <CreateQuestion frame={courseFrame(course)} />}
    </WithCourse>
  )
}

/** One question of the course's bank (UC-19 steps 3–5). Figma 341:17322. */
export function QuestionPage({ courseId, questionId }: { courseId: string; questionId: string }) {
  return (
    <WithCourse courseId={courseId}>
      {(course) => <EditQuestion frame={courseFrame(course)} questionId={questionId} />}
    </WithCourse>
  )
}

const sameBank = (a: Bank, b: Bank) => a.kind === b.kind && a.id === b.id

/** One question, in the pages of a course or of an exam: only one of the bank shown there. */
export function EditQuestion({ frame, questionId }: { frame: BankFrame; questionId: string }) {
  const query = useQuery(questionQuery(questionId))
  if (query.data && sameBank(bankOf(query.data.question), frame.bank)) {
    return (
      <EditForm
        // A new reading (after a conflict) starts the form again.
        key={query.dataUpdatedAt}
        frame={frame}
        initial={query.data}
        reload={() => void query.refetch()}
      />
    )
  }
  if (!query.data && !query.isError) return <ContentSkeleton />
  const missing =
    query.data || (query.error instanceof ApiError && [400, 404].includes(query.error.status))
  return missing ? (
    <EmptyState
      title="Không tìm thấy câu hỏi"
      description="Câu hỏi không tồn tại, không thuộc ngân hàng này hoặc bạn không phụ trách ngân hàng có câu này."
      action={
        <Button asChild size="m">
          <ListLink place={frame.place}>Ngân hàng câu hỏi</ListLink>
        </Button>
      }
    />
  ) : (
    <LoadFailed onRetry={() => void query.refetch()} />
  )
}

function Heading({
  frame,
  title,
  description,
  children,
}: {
  frame: BankFrame
  title: string
  description?: ReactNode
  children: ReactNode
}) {
  return (
    <>
      <Breadcrumb parent={frame.crumbs} current={title} />
      <div className="flex flex-wrap items-start justify-between gap-x-4">
        <PageHeader title={title} description={description} />
        <div className="mb-6 flex flex-wrap items-center gap-3">{children}</div>
      </div>
    </>
  )
}

type Labels = { usage: Usage; difficulty: Difficulty; topicIds: string[] }

function Classification({
  bank,
  value,
  onChange,
}: {
  bank: Bank
  value: Labels
  onChange: (value: Labels) => void
}) {
  const uid = useId()
  const topics = useQuery(topicsQuery(bank))
  return (
    <section aria-label="Phân loại" className={CARD}>
      <h2 className={CARD_TITLE}>Phân loại</h2>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1.5 text-sm leading-[21px] font-semibold">Topic</legend>
        {topics.data?.map((topic) => (
          <label key={topic.id} className="flex items-start gap-2.5 text-sm leading-[21px]">
            <Checkbox
              className="mt-0.5"
              checked={value.topicIds.includes(topic.id)}
              onCheckedChange={(checked) =>
                onChange({
                  ...value,
                  topicIds:
                    checked === true
                      ? [...value.topicIds, topic.id]
                      : value.topicIds.filter((id) => id !== topic.id),
                })
              }
            />
            <span className="wrap-anywhere">{topic.name}</span>
          </label>
        ))}
        {topics.data?.length === 0 ? (
          <p className="text-[13px] leading-5 text-muted-foreground">
            Ngân hàng chưa có topic. Thêm bằng nút Quản lý topic ở danh sách câu hỏi.
          </p>
        ) : null}
        {topics.isError ? (
          <p role="alert" className="text-[13px] leading-5 text-destructive">
            Không tải được topic.
          </p>
        ) : null}
      </fieldset>
      <FormField id={`${uid}-difficulty`} label="Độ khó">
        <Select
          id={`${uid}-difficulty`}
          value={value.difficulty}
          onChange={(e) => onChange({ ...value, difficulty: e.target.value as Difficulty })}
        >
          {optionsOf(DIFFICULTY_LABEL).map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </Select>
      </FormField>
      {examOnly(bank) ? (
        <p className="text-[13px] leading-5 text-muted-foreground">
          Câu trong ngân hàng riêng của kỳ thi chỉ dùng cho kỳ thi.
        </p>
      ) : (
        <FormField
          id={`${uid}-usage`}
          label="Phạm vi"
          hint="Kỳ thi chỉ dùng câu có phạm vi Kỳ thi hoặc Cả hai."
        >
          <Select
            id={`${uid}-usage`}
            value={value.usage}
            onChange={(e) => onChange({ ...value, usage: e.target.value as Usage })}
          >
            {optionsOf(USAGE_LABEL).map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </Select>
        </FormField>
      )}
    </section>
  )
}

/** A new question of the bank shown (UC-19 step 3). */
export function CreateQuestion({ frame }: { frame: BankFrame }) {
  const backToList = useBackToList(frame.place)
  const create = useCreateQuestion(frame.bank)
  const { failure, clear, showInvalid, showError } = useSaveFailure()
  const [type, setType] = useState<QuestionType>('SINGLE')
  const [content, setContent] = useState<QuestionContent>(BLANK)
  const [labels, setLabels] = useState<Labels>({
    // Written from an exam's pages, it is most likely for exams.
    usage: frame.place.kind === 'exam' ? 'EXAM' : 'PRACTICE',
    difficulty: 'MEDIUM',
    topicIds: [],
  })
  const [errors, setErrors] = useState<ContentErrors>({})
  const dirty =
    content.stem.trim() !== '' ||
    content.options.some((o) => type !== 'TRUE_FALSE' && o.text.trim()) ||
    content.acceptedAnswers.some((a) => a.trim())

  function save(approve: boolean) {
    if (create.isPending) return
    clear()
    const sent = trimmed(content)
    const found = check(type, sent)
    setErrors(found)
    if (Object.keys(found).length) return showInvalid(asFieldErrors(found))
    create.mutate(
      { type, ...labels, content: sent, approve },
      {
        onSuccess: backToList,
        onError: (error) => showError(error),
      },
    )
  }

  return (
    <form
      noValidate
      onSubmit={(event: FormEvent) => {
        event.preventDefault()
        save(false)
      }}
    >
      <SaveFailedToast failure={failure} title="Chưa lưu được câu hỏi" onClose={clear} />
      <LeaveGuard isDirty={() => dirty} of="câu hỏi" />
      <Heading frame={frame} title="Thêm câu hỏi">
        <Button
          type="submit"
          variant="outline"
          size="m"
          className="border-input bg-surface"
          disabled={create.isPending}
        >
          Lưu nháp
        </Button>
        <Button type="button" size="m" disabled={create.isPending} onClick={() => save(true)}>
          {create.isPending ? 'Đang lưu…' : 'Lưu và duyệt'}
        </Button>
      </Heading>
      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
        <section aria-label="Nội dung" className={CARD}>
          <SegmentedControl<QuestionType>
            label="Loại câu"
            options={optionsOf(TYPE_LABEL).map((o) => ({ ...o, content: o.label }))}
            value={type}
            onChange={(next) => {
              setContent(withType(content, type, next))
              setType(next)
              setErrors({})
            }}
            itemClassName="px-3.5 text-sm font-medium whitespace-nowrap aria-pressed:font-semibold"
          />
          <ContentFields
            type={type}
            content={content}
            errors={errors}
            onChange={(next) => {
              setContent(next)
              setErrors({})
            }}
          />
        </section>
        <Classification bank={frame.bank} value={labels} onChange={setLabels} />
      </div>
    </form>
  )
}

const labelsOf = (question: QuestionDetail): Labels => ({
  usage: question.usage,
  difficulty: question.difficulty,
  topicIds: question.topics.map((t) => t.id),
})

const sameTopics = (a: string[], b: string[]) => [...a].sort().join() === [...b].sort().join()

function EditForm({
  frame,
  initial,
  reload,
}: {
  frame: BankFrame
  initial: LoadedQuestion
  reload: () => void
}) {
  const [{ question, etag }, setLoaded] = useState(initial)
  const save = useSaveQuestion(question)
  const setStatus = useSetStatus(question)
  const { failure, clear, showInvalid, showError } = useSaveFailure()
  const [tab, setTab] = useState<'content' | 'versions'>('content')
  const [content, setContent] = useState(question.content)
  const [labels, setLabels] = useState(labelsOf(question))
  const [errors, setErrors] = useState<ContentErrors>({})
  const [notice, setNotice] = useState<string | null>(null)
  const sent = trimmed(content)
  const contentChanged = JSON.stringify(sent) !== JSON.stringify(trimmed(question.content))
  const patch: QuestionPatch = {
    ...(contentChanged && { content: sent }),
    ...(labels.usage !== question.usage && { usage: labels.usage }),
    ...(labels.difficulty !== question.difficulty && { difficulty: labels.difficulty }),
    ...(!sameTopics(labels.topicIds, labelsOf(question).topicIds) && {
      topicIds: labels.topicIds,
    }),
  }
  const dirty = Object.keys(patch).length > 0
  const busy = save.isPending || setStatus.isPending

  function submit(event: FormEvent) {
    event.preventDefault()
    if (busy || !dirty) return
    setNotice(null)
    clear()
    const found = contentChanged ? check(question.type, sent) : {}
    setErrors(found)
    if (Object.keys(found).length) {
      setTab('content')
      return showInvalid(asFieldErrors(found))
    }
    save.mutate(
      { patch, etag },
      {
        onSuccess: (next) => {
          setLoaded(next)
          // What was typed while saving stays, still to save.
          setContent((now) => (now === content ? next.question.content : now))
          setLabels((now) => (now === labels ? labelsOf(next.question) : now))
          setNotice(contentChanged ? `Đã lưu phiên bản ${next.question.versionNo}.` : 'Đã lưu.')
        },
        onError: (error) => (isConflict(error) ? window.scrollTo({ top: 0 }) : showError(error)),
      },
    )
  }

  function changeStatus(status: 'DRAFT' | 'APPROVED' | 'RETIRED') {
    setNotice(null)
    clear()
    setStatus.mutate(status, { onSuccess: setLoaded, onError: (error) => showError(error) })
  }

  return (
    <form noValidate onSubmit={submit}>
      <SaveFailedToast failure={failure} title="Chưa lưu được câu hỏi" onClose={clear} />
      <LeaveGuard isDirty={() => dirty} of="câu hỏi" />
      <Heading
        frame={frame}
        title="Câu hỏi"
        description={[
          TYPE_LABEL[question.type],
          `Phiên bản ${question.versionNo}`,
          SOURCE_LABEL[question.source],
          `Cập nhật ${updatedLabel(question.updatedAt)}`,
        ].join(' · ')}
      >
        <p role="status" className="flex items-center gap-1.5 text-[13px] text-success">
          {notice && !dirty ? (
            <>
              <CircleCheck aria-hidden className="size-4" />
              {notice}
            </>
          ) : null}
        </p>
        <Button type="submit" size="m" disabled={!dirty || busy}>
          {save.isPending
            ? 'Đang lưu…'
            : contentChanged
              ? 'Lưu thành phiên bản mới'
              : 'Lưu thay đổi'}
        </Button>
      </Heading>
      {isConflict(save.error) ? (
        <Alert variant="warning" className="mb-5" dismissible>
          <CircleAlert />
          <AlertDescription className="flex flex-wrap items-center gap-x-4 gap-y-2 text-[13px] leading-5">
            Câu hỏi vừa được sửa ở nơi khác nên chưa lưu được. Tải bản mới nhất sẽ bỏ những gì bạn
            vừa sửa.
            <Button type="button" variant="outline" size="s" className="bg-surface" onClick={reload}>
              Tải bản mới nhất
            </Button>
          </AlertDescription>
        </Alert>
      ) : null}
      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
        <section aria-label="Nội dung" className={CARD}>
          <div className="w-fit">
            <SegmentedControl
              label="Phần của câu hỏi"
              options={[
                { value: 'content' as const, label: 'Nội dung', content: 'Nội dung' },
                { value: 'versions' as const, label: 'Lịch sử', content: 'Lịch sử phiên bản' },
              ]}
              value={tab}
              onChange={setTab}
              itemClassName="px-3.5 text-sm font-medium"
            />
          </div>
          {tab === 'versions' ? (
            <Versions question={question} />
          ) : (
            <>
              {contentChanged && question.answerCount > 0 ? (
                <Alert variant="warning" role="note" dismissible>
                  <CircleAlert />
                  <AlertDescription className="text-[13px] leading-5">
                    Câu đã có {question.answerCount} lượt trả lời. Lưu sẽ tạo phiên bản{' '}
                    {question.versionNo + 1}; bài đã làm giữ phiên bản cũ.
                  </AlertDescription>
                </Alert>
              ) : null}
              <ContentFields
                type={question.type}
                content={content}
                errors={errors}
                onChange={(next) => {
                  setContent(next)
                  setErrors({})
                }}
              />
            </>
          )}
        </section>
        <div className="flex flex-col gap-5">
          <Classification bank={frame.bank} value={labels} onChange={setLabels} />
          <StatusCard question={question} busy={busy} onChange={changeStatus} />
          <section aria-label="Thống kê" className={CARD}>
            <h2 className={CARD_TITLE}>Thống kê</h2>
            <dl className="grid grid-cols-2 gap-3">
              <div>
                <dt className="text-[13px] text-muted-foreground">Lượt trả lời</dt>
                <dd className="text-lg font-semibold">{question.answerCount}</dd>
              </div>
              <div>
                <dt className="text-[13px] text-muted-foreground">Tỉ lệ đúng</dt>
                <dd className="text-lg font-semibold">
                  {question.correctPct === null ? '—' : shareLabel(question.correctPct)}
                </dd>
              </div>
            </dl>
          </section>
          <Uses question={question} />
        </div>
      </div>
    </form>
  )
}

function StatusCard({
  question: { status },
  busy,
  onChange,
}: {
  question: QuestionDetail
  busy: boolean
  onChange: (status: 'DRAFT' | 'APPROVED' | 'RETIRED') => void
}) {
  const choices = [
    { to: 'APPROVED' as const, label: status === 'RETIRED' ? 'Dùng lại' : 'Duyệt' },
    { to: 'DRAFT' as const, label: 'Chuyển về Nháp' },
    { to: 'RETIRED' as const, label: 'Ngưng dùng' },
  ].filter((choice) => choice.to !== status)
  return (
    <section aria-label="Trạng thái" className={CARD}>
      <div className="flex items-center justify-between gap-3">
        <h2 className={CARD_TITLE}>Trạng thái</h2>
        <Pill tone={QUESTION_STATUS_TONE[status]}>{QUESTION_STATUS_LABEL[status]}</Pill>
      </div>
      <p className="text-[13px] leading-5 text-muted-foreground">
        {status === 'APPROVED'
          ? 'Quiz, video và kỳ thi dùng được câu này.'
          : 'Người học không gặp câu này cho đến khi được duyệt.'}
      </p>
      <div className="flex flex-wrap gap-2">
        {choices.map(({ to, label }) => (
          <Button
            key={to}
            type="button"
            size="s"
            variant={to === 'APPROVED' ? 'default' : 'outline'}
            className={to === 'APPROVED' ? undefined : 'border-input bg-surface'}
            disabled={busy}
            onClick={() => onChange(to)}
          >
            {label}
          </Button>
        ))}
      </div>
    </section>
  )
}

const USE_LABEL = { QUIZ: 'Quiz', VIDEO: 'Video', EXAM: 'Kỳ thi' }
const USE_LINK =
  'rounded-sm font-medium underline-offset-4 outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50'

function Uses({ question }: { question: QuestionDetail }) {
  return (
    <section aria-label="Đang dùng ở" className={CARD}>
      <h2 className={CARD_TITLE}>Đang dùng ở</h2>
      {question.uses.length ? (
        <ul className="flex flex-col gap-2 text-sm leading-[21px]">
          {question.uses.map((use) => (
            <li key={`${use.kind}-${use.id}`} className="wrap-anywhere">
              <span className="text-muted-foreground">{USE_LABEL[use.kind]} · </span>
              {use.kind === 'EXAM' ? (
                <Link
                  to="/teach/exams/$examId/questions"
                  params={{ examId: use.id }}
                  className={USE_LINK}
                >
                  {use.title}
                </Link>
              ) : (
                <Link
                  to="/teach/lessons/$lessonId/edit"
                  params={{ lessonId: use.id }}
                  className={USE_LINK}
                >
                  {use.title}
                </Link>
              )}
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-[13px] leading-5 text-muted-foreground">
          Chưa bài học hay kỳ thi nào chỉ định câu này.
        </p>
      )}
    </section>
  )
}

function Versions({ question }: { question: QuestionDetail }) {
  const query = useQuery(versionsQuery(question.id, question.versionNo))
  if (query.isError) return <LoadFailed onRetry={() => void query.refetch()} />
  if (!query.data) {
    return (
      <p role="status" className="text-[13px] leading-5 text-muted-foreground">
        Đang tải…
      </p>
    )
  }
  return (
    <ol className="flex flex-col divide-y">
      {query.data.map(({ id, versionNo, content, createdAt, createdByName }) => (
        <li key={id} className="flex flex-col gap-2 py-4 first:pt-0 last:pb-0">
          <p className="text-[13px] leading-5 text-muted-foreground">
            <span className="font-semibold text-foreground">Phiên bản {versionNo}</span>
            {versionNo === question.versionNo ? ' (đang dùng)' : ''} · {updatedLabel(createdAt)}
            {createdByName ? ` · ${createdByName}` : ''}
          </p>
          <p className="text-sm leading-[21px] whitespace-pre-line wrap-anywhere">{content.stem}</p>
          {hasOptions(question.type) ? (
            <ul className="flex flex-col gap-1">
              {content.options.map((option, i) => (
                <li
                  key={option.id}
                  className={cn(
                    'flex items-start gap-1.5 text-[13px] leading-5 wrap-anywhere',
                    option.isCorrect ? 'text-success' : 'text-muted-foreground',
                  )}
                >
                  {letterOf(i)}. {option.text}
                  {option.isCorrect ? (
                    <Check aria-label="(đúng)" className="mt-1 size-3.5 shrink-0" />
                  ) : null}
                </li>
              ))}
            </ul>
          ) : content.acceptedAnswers.length ? (
            <p className="text-[13px] leading-5 text-success">
              {content.acceptedAnswers.join('; ')}
            </p>
          ) : null}
          {content.explanation ? (
            <p className="text-[13px] leading-5 text-muted-foreground">
              Giải thích: {content.explanation}
            </p>
          ) : null}
        </li>
      ))}
    </ol>
  )
}
