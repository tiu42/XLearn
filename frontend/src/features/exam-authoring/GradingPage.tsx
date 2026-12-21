import { useId, useState, type FormEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { ClipboardCheck } from 'lucide-react'

import { Breadcrumb } from '@/components/app/Breadcrumb'
import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { Pill } from '@/components/app/course/Pill'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { FormField } from '@/features/auth/FormField'
import { LeaveGuard } from '@/features/authoring/LeaveGuard'
import { formatPoints, formatTimeDay } from '@/features/exam/format'
import { Explanation, OptionsResult } from '@/features/question/OptionsResult'
import { TYPE_LABEL } from '@/features/question-bank/format'
import { ApiError } from '@/lib/problem'

import {
  gradingAttemptQuery,
  useGradeAnswer,
  type GradingAttempt,
  type GradingQuestion,
} from './api'
import { examError } from './errors'
import { toNumber } from './form'
import { percent } from './format'

/**
 * One attempt, with every answer: to read it, grade what waits and correct a score (UC-20 step 5,
 * 6a). Figma 350:19711, without the note to the learner, which has no place in the results.
 */
export function GradingPage({ examId, attemptId }: { examId: string; attemptId: string }) {
  const query = useQuery(gradingAttemptQuery(attemptId))
  if (query.data) return <Attempt attempt={query.data} />
  if (!query.isError) {
    return (
      <div role="status" aria-label="Đang tải bài làm">
        <div className="h-[560px] animate-in animate-pulse rounded-2xl border bg-subtle" />
      </div>
    )
  }
  const { error } = query
  const status = error instanceof ApiError ? error.status : 0
  const inProgress = error instanceof ApiError && error.code === 'ATTEMPT_IN_PROGRESS'
  return (
    <EmptyState
      icon={<ClipboardCheck />}
      title={
        inProgress
          ? 'Thí sinh đang làm bài'
          : status === 404 || status === 400
            ? 'Không tìm thấy bài làm'
            : 'Không tải được bài làm'
      }
      description={
        inProgress
          ? 'Xem và chấm được sau khi bài được nộp.'
          : status === 404 || status === 400
            ? 'Bài làm không tồn tại hoặc bạn không phụ trách kỳ thi này.'
            : 'Kiểm tra kết nối mạng rồi thử lại.'
      }
      action={
        <Button asChild size="m">
          <Link to="/teach/exams/$examId/attempts" params={{ examId }}>
            Về danh sách bài làm
          </Link>
        </Button>
      }
    />
  )
}

function Attempt({ attempt: view }: { attempt: GradingAttempt }) {
  const { attempt, user, examId } = view
  /** Positions with a score typed and not saved. */
  const [typed, setTyped] = useState<ReadonlySet<number>>(new Set())
  const waiting = view.questions.filter((question) => question.waiting)

  function setTouched(position: number, touched: boolean) {
    setTyped((now) => {
      if (now.has(position) === touched) return now
      const next = new Set(now)
      if (touched) next.add(position)
      else next.delete(position)
      return next
    })
  }

  return (
    <>
      <LeaveGuard
        isDirty={() => typed.size > 0}
        loses="Điểm vừa nhập nhưng chưa lưu sẽ mất."
      />
      <Breadcrumb
        parent={[
          <Link to="/teach/exams">Kỳ thi</Link>,
          <Link to="/teach/exams/$examId/attempts" params={{ examId }}>
            {view.examTitle}
          </Link>,
        ]}
        current={user.fullName}
      />
      <PageHeader
        title={user.fullName}
        description={
          <span className="mt-1 flex flex-wrap items-center gap-2.5 text-[13px]">
            {view.waitingCount > 0 ? (
              <Pill tone="warning">Còn {view.waitingCount} câu chờ chấm</Pill>
            ) : (
              <Pill tone={attempt.passed ? 'success' : 'neutral'}>
                {attempt.passed ? 'Đạt' : 'Chưa đạt'}
              </Pill>
            )}
            {[
              user.email,
              user.departmentName,
              `Lượt ${attempt.attemptNo}`,
              attempt.submittedAt
                ? `${attempt.autoSubmitted ? 'Tự nộp' : 'Nộp'} ${formatTimeDay(attempt.submittedAt)}`
                : null,
            ]
              .filter(Boolean)
              .join(' · ')}
          </span>
        }
      />
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_280px]">
        <ol className="flex flex-col gap-5">
          {view.questions.map((question) => (
            <li key={question.position}>
              <Question
                attemptId={attempt.id}
                question={question}
                resultsPublished={view.resultsPublished}
                onTouched={(touched) => setTouched(question.position, touched)}
              />
            </li>
          ))}
        </ol>
        <aside className="flex flex-col gap-4 rounded-2xl border bg-card p-5 xl:sticky xl:top-[84px]">
          <div aria-live="polite">
            <p className="text-[13px] leading-5 text-muted-foreground">Điểm bài làm</p>
            <p className="text-[26px] leading-[34px] font-bold">
              {attempt.score === null || attempt.maxScore === null
                ? 'Chờ chấm'
                : `${formatPoints(attempt.score)}/${formatPoints(attempt.maxScore)}`}
            </p>
            <p className="text-[13px] leading-5 text-muted-foreground">
              Đạt từ {percent(view.passScorePct)}.{' '}
              {view.resultsPublished ? 'Điểm đã công bố.' : 'Điểm chưa công bố.'}
            </p>
          </div>
          {waiting.length > 0 ? (
            <nav aria-label="Câu chờ chấm">
              <h2 className="mb-1.5 text-sm font-semibold">Câu chờ chấm</h2>
              <ul className="flex flex-wrap gap-2">
                {waiting.map((question) => (
                  <li key={question.position}>
                    <Button
                      variant="outline"
                      size="s"
                      className="border-input bg-surface"
                      onClick={() => goTo(question.position)}
                    >
                      Câu {question.position}
                    </Button>
                  </li>
                ))}
              </ul>
            </nav>
          ) : null}
          {view.nextPendingAttemptId ? (
            <Button
              asChild
              variant={waiting.length ? 'outline' : 'default'}
              size="m"
              className={waiting.length ? 'border-input bg-surface' : undefined}
            >
              <Link
                to="/teach/exams/$examId/attempts/$attemptId"
                params={{ examId, attemptId: view.nextPendingAttemptId }}
              >
                Bài chờ chấm tiếp theo
              </Link>
            </Button>
          ) : waiting.length === 0 ? (
            <p className="text-[13px] leading-5 text-muted-foreground">
              Không còn bài nào chờ chấm trong kỳ thi này.
            </p>
          ) : null}
        </aside>
      </div>
    </>
  )
}

const anchor = (position: number) => `cham-cau-${position}`

/** Moves to a question that waits, ready to type its score. */
function goTo(position: number) {
  const card = document.getElementById(anchor(position))
  card?.scrollIntoView({ block: 'start' })
  card?.querySelector('input')?.focus({ preventScroll: true })
}

function Question({
  attemptId,
  question: item,
  resultsPublished,
  onTouched,
}: {
  attemptId: string
  question: GradingQuestion
  resultsPublished: boolean
  onTouched: (touched: boolean) => void
}) {
  const [editing, setEditing] = useState(false)
  const { question } = item
  const isText = question.type === 'FILL' || question.type === 'SHORT_TEXT'
  const answer = item.response?.textAnswer?.trim()
  const regraded = item.gradedAt !== null

  function close() {
    setEditing(false)
    onTouched(false)
  }

  return (
    <article
      id={anchor(item.position)}
      aria-labelledby={`${anchor(item.position)}-de`}
      className="flex scroll-mt-[84px] flex-col gap-4 rounded-2xl border bg-card p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm leading-[21px]">
          <span className="font-semibold text-primary-700">Câu {item.position}</span>
          <span className="text-muted-foreground">
            {' '}
            · {TYPE_LABEL[question.type]} ·{' '}
            {item.score === null ? '' : `${formatPoints(item.score)}/`}
            {formatPoints(item.points)} điểm
          </span>
        </p>
        {item.waiting ? (
          <Pill tone="warning">Chờ chấm</Pill>
        ) : regraded ? (
          <Pill>Chấm tay</Pill>
        ) : item.isCorrect === null ? null : (
          <Pill tone={item.isCorrect ? 'success' : 'brand'}>{item.isCorrect ? 'Đúng' : 'Sai'}</Pill>
        )}
      </div>
      <p
        id={`${anchor(item.position)}-de`}
        className="text-base leading-6 font-semibold whitespace-pre-line wrap-anywhere"
      >
        {question.stem}
      </p>
      {isText ? (
        <>
          <Text title="Bài làm" text={answer} />
          {item.acceptedAnswers?.length ? (
            <Text title="Đáp án gợi ý" text={item.acceptedAnswers.join('\n')} />
          ) : null}
        </>
      ) : (
        <OptionsResult
          type={question.type}
          options={question.options ?? []}
          selectedKeys={item.response?.selectedKeys ?? []}
          correctKeys={item.correctKeys}
          isCorrect={item.isCorrect}
          chooser="Thí sinh"
        />
      )}
      {item.explanation ? <Explanation text={item.explanation} /> : null}
      {regraded && item.gradedAt ? (
        <p className="text-[13px] leading-5 text-muted-foreground">
          {item.gradedBy ?? 'Người chấm'} chấm lúc {formatTimeDay(item.gradedAt)}
          {item.autoScore === null ? '' : ` · máy chấm ${formatPoints(item.autoScore)} điểm`}
          {item.gradeReason ? ` · Lý do: ${item.gradeReason}` : ''}
        </p>
      ) : null}
      {item.waiting || editing ? (
        <GradeForm
          attemptId={attemptId}
          item={item}
          warning={resultsPublished && !item.waiting}
          onTouched={onTouched}
          onDone={close}
          onCancel={item.waiting ? undefined : close}
        />
      ) : (
        <Button
          variant="outline"
          size="s"
          className="w-fit border-input bg-surface"
          aria-label={`Sửa điểm câu ${item.position}`}
          onClick={() => setEditing(true)}
        >
          Sửa điểm
        </Button>
      )}
    </article>
  )
}

function Text({ title, text }: { title: string; text: string | undefined }) {
  return (
    <div>
      <h3 className="mb-1.5 text-[13px] leading-5 font-semibold text-muted-foreground">{title}</h3>
      <p className="max-h-96 overflow-y-auto rounded-xl bg-subtle px-4 py-3 text-sm leading-[21px] whitespace-pre-wrap wrap-anywhere">
        {text || <span className="text-muted-foreground italic">Không trả lời</span>}
      </p>
    </div>
  )
}

/** The first grade needs no reason; changing one does (6a), and both are written down. */
function GradeForm({
  attemptId,
  item,
  warning,
  onTouched,
  onDone,
  onCancel,
}: {
  attemptId: string
  item: GradingQuestion
  warning: boolean
  onTouched: (touched: boolean) => void
  onDone: () => void
  onCancel?: () => void
}) {
  const uid = useId()
  const grade = useGradeAnswer(attemptId)
  const [score, setScore] = useState(
    item.score === null ? '' : String(item.score).replace('.', ','),
  )
  const [reason, setReason] = useState('')
  const [checked, setChecked] = useState(false)
  const value = toNumber(score)
  const badScore = !(value >= 0 && value <= item.points)
  const needsReason = item.score !== null && value !== item.score
  const noReason = needsReason && reason.trim() === ''

  async function submit(event: FormEvent) {
    event.preventDefault()
    setChecked(true)
    if (badScore || noReason || grade.isPending) return
    try {
      await grade.mutateAsync({ position: item.position, score: value, reason: reason.trim() || null })
      onDone()
    } catch {
      // Shown below.
    }
  }

  return (
    <form
      noValidate
      onSubmit={(event) => void submit(event)}
      className="flex flex-col gap-3.5 border-t pt-4"
    >
      <div className="grid gap-3.5 sm:grid-cols-[160px_minmax(0,1fr)]">
        <FormField
          id={`${uid}-score`}
          label="Điểm"
          error={
            checked && badScore ? `Nhập từ 0 đến ${formatPoints(item.points)}.` : undefined
          }
          hint={`Tối đa ${formatPoints(item.points)}.`}
        >
          <Input
            id={`${uid}-score`}
            inputMode="decimal"
            autoComplete="off"
            value={score}
            aria-invalid={checked && badScore}
            aria-describedby={`${uid}-score-${checked && badScore ? 'error' : 'hint'}`}
            onChange={(event) => {
              setScore(event.target.value)
              onTouched(true)
            }}
          />
        </FormField>
        <FormField
          id={`${uid}-reason`}
          label={item.score === null ? 'Ghi chú' : 'Lý do sửa điểm'}
          error={checked && noReason ? 'Nhập lý do sửa điểm.' : undefined}
          hint={
            item.score === null
              ? 'Không bắt buộc. Thí sinh không thấy.'
              : 'Bắt buộc, được ghi vào nhật ký. Thí sinh không thấy.'
          }
        >
          <Textarea
            id={`${uid}-reason`}
            rows={2}
            className="min-h-16"
            maxLength={500}
            value={reason}
            aria-invalid={checked && noReason}
            onChange={(event) => {
              setReason(event.target.value)
              onTouched(true)
            }}
          />
        </FormField>
      </div>
      {warning ? (
        <p className="text-[13px] leading-5 text-warning">
          Điểm đã công bố: thí sinh thấy điểm mới ngay. Chứng chỉ đã cấp và khóa đã hoàn thành được
          giữ nguyên.
        </p>
      ) : null}
      {grade.isError ? (
        <p role="alert" className="text-[13px] leading-5 text-destructive">
          {examError(grade.error)}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" size="s" disabled={grade.isPending}>
          {grade.isPending ? 'Đang lưu…' : 'Lưu điểm'}
        </Button>
        {item.score === null
          ? [0, 0.5, 1].map((part) => {
              const points = Math.round(item.points * part * 100) / 100
              return (
                <Button
                  key={part}
                  type="button"
                  variant="outline"
                  size="s"
                  className="border-input bg-surface"
                  onClick={() => {
                    setScore(String(points).replace('.', ','))
                    onTouched(true)
                  }}
                >
                  {formatPoints(points)} điểm
                </Button>
              )
            })
          : null}
        {onCancel ? (
          <Button
            type="button"
            variant="ghost"
            size="s"
            disabled={grade.isPending}
            onClick={onCancel}
          >
            Hủy
          </Button>
        ) : null}
      </div>
    </form>
  )
}
