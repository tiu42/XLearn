import { useRef, useState } from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import { Check, CircleAlert, Copy } from 'lucide-react'
import { useLocation, useNavigate, useRouteContext } from '@tanstack/react-router'
import { useForm } from 'react-hook-form'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { CoverField } from '@/features/authoring/CoverField'
import { FormCard } from '@/features/authoring/CourseForm'
import { InstructorsDialog } from '@/features/authoring/InstructorsDialog'
import { LeaveGuard } from '@/features/authoring/LeaveGuard'
import { SaveFailedToast } from '@/features/authoring/SaveFailedToast'
import { useCoverDraft } from '@/features/authoring/use-cover-draft'
import { useSaveFailure } from '@/features/authoring/use-save-failure'
import { formatPoints, formatTimeDay } from '@/features/exam/format'

import {
  downloadSebConfig,
  useSaveSettings,
  useSetExamInstructors,
  useSetSebConfig,
  type AuthoringExam,
  type LoadedExam,
} from './api'
import { examError, isConflict, isLocked } from './errors'
import { ExamForm } from './ExamForm'
import {
  ConflictNotice,
  ExamHeader,
  ExamPage,
  LockedNotice,
  OwnerOnlyNotice,
  type ExamPageProps,
} from './ExamPage'
import './history'
import { examSchema, showServerErrors, toPatch, toValues, type ExamValues } from './form'

/** SCR-I11, tab "Cấu hình" (UC-20 steps 1, 2 and 6). Figma 349:19166. */
export function SettingsPage({ examId }: { examId: string }) {
  return (
    <ExamPage examId={examId}>{(props) => <Editor key={props.etag} {...props} />}</ExamPage>
  )
}

function Editor({ reload, notice, setNotice, ...initial }: ExamPageProps) {
  // Ahead of the page only when the settings were saved but not the cover.
  const [ahead, setAhead] = useState<LoadedExam | null>(null)
  const { exam, etag } = ahead ?? initial
  const save = useSaveSettings(exam.id)
  const cover = useCoverDraft(exam.coverUrl)
  const coverFailed = useLocation({ select: (l) => l.state.examCoverFailed })
  const form = useForm<ExamValues>({
    resolver: zodResolver(examSchema),
    defaultValues: toValues(exam),
  })
  const isDirty = form.formState.isDirty || cover.isDirty
  const { failure, clear, showInvalid, showError } = useSaveFailure()
  /** Settings are the owner's; an invited instructor only reads them (22/12/2026). */
  const owner = exam.myRole === 'OWNER'
  const { me } = useRouteContext({ from: '/teach' })
  const navigate = useNavigate()
  const [changingInstructors, setChangingInstructors] = useState(false)
  const setInstructors = useSetExamInstructors(exam.id)

  const submit = form.handleSubmit(async (values) => {
    setNotice(null)
    clear()
    const settings = toPatch(exam, values)
    if (Object.keys(settings).length === 0 && !cover.isDirty) {
      form.reset(toValues(exam)) // only spaces, say
      return
    }
    try {
      // The saved exam is a new version, which starts this page again.
      const next = await save.mutateAsync({ settings, cover: cover.change, etag })
      if (next.coverError) {
        setAhead(next)
        form.reset(toValues(next.exam))
        showError(next.coverError, `Chưa lưu được ảnh bìa: ${examError(next.coverError)}`)
        return
      }
      setNotice('Đã lưu thay đổi.')
    } catch (error) {
      if (isConflict(error)) return window.scrollTo({ top: 0 })
      showServerErrors(form, error as Error)
      showError(error as Error, examError(error))
    }
  }, showInvalid)

  return (
    <form noValidate onSubmit={(event) => void submit(event)}>
      <SaveFailedToast failure={failure} title="Chưa lưu được kỳ thi" onClose={clear} />
      <LeaveGuard isDirty={() => isDirty} of="kỳ thi" />
      <ExamHeader exam={exam} notice={notice} setNotice={setNotice} isDirty={isDirty}>
        {owner && !exam.course ? (
          <Button
            type="button"
            variant="outline"
            size="m"
            className="border-input bg-surface"
            onClick={() => {
              setInstructors.reset()
              setChangingInstructors(true)
            }}
          >
            Người phụ trách
          </Button>
        ) : null}
        {owner ? (
          <Button type="submit" size="m" disabled={save.isPending || !isDirty}>
            {save.isPending ? 'Đang lưu…' : 'Lưu thay đổi'}
          </Button>
        ) : null}
      </ExamHeader>
      {owner ? null : <OwnerOnlyNotice exam={exam} what="Thiết lập kỳ thi" />}
      {changingInstructors ? (
        <InstructorsDialog
          instructors={exam.instructors}
          of="kỳ thi"
          me={me}
          saving={setInstructors.isPending}
          error={setInstructors.error}
          onClose={() => setChangingInstructors(false)}
          onSave={(input, left) =>
            setInstructors.mutate(
              { ...input, etag },
              {
                onSuccess: () => {
                  // The page starts again with the new version.
                  if (left) void navigate({ to: '/teach/exams', replace: true })
                  else setNotice('Đã đổi người phụ trách.')
                },
              },
            )
          }
        />
      ) : null}
      <ConflictNotice error={save.error} reload={reload} />
      <LockedNotice exam={exam} />
      {coverFailed && !exam.coverUrl && !cover.isDirty ? (
        <Alert variant="warning" className="mb-5" dismissible>
          <CircleAlert />
          <AlertDescription className="text-[13px] leading-5">
            Đã tạo kỳ thi nhưng chưa lưu được ảnh bìa. Hãy chọn lại ảnh.
          </AlertDescription>
        </Alert>
      ) : null}
      <ExamForm
        form={form}
        locked={exam.attemptCount > 0}
        archived={exam.state === 'ARCHIVED'}
        readOnly={!owner}
        courseLabel={exam.course ? `${exam.course.code} · ${exam.course.title}` : 'Kỳ thi độc lập'}
        cover={
          <CoverField
            url={cover.url}
            fallbackUrl={exam.courseCoverUrl}
            busy={save.isPending || !owner || exam.state === 'ARCHIVED'}
            onPick={cover.pick}
            onRemove={cover.remove}
          />
        }
        sebConfig={
          <SebConfig exam={exam} owner={owner} hasUnsavedChanges={isDirty} onDone={setNotice} />
        }
        aside={<Summary exam={exam} />}
      />
    </form>
  )
}

/** UC-20 step 6: the file made here or uploaded, and its Config Key. Learners never get it. */
function SebConfig({
  exam,
  owner,
  hasUnsavedChanges,
  onDone,
}: {
  exam: AuthoringExam
  owner: boolean
  hasUnsavedChanges: boolean
  onDone: (notice: string) => void
}) {
  const setConfig = useSetSebConfig(exam.id)
  const input = useRef<HTMLInputElement>(null)
  const [failed, setFailed] = useState<unknown>(null)
  const [copied, setCopied] = useState(false)
  const config = exam.sebConfig

  async function send(file: File | null) {
    setFailed(null)
    try {
      await setConfig.mutateAsync(file)
      onDone(file ? 'Đã nhận tệp .seb.' : 'Đã tạo lại tệp .seb.')
    } catch (error) {
      setFailed(error)
    }
  }

  async function copy(key: string) {
    try {
      await navigator.clipboard.writeText(key)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      // Not allowed by the browser: the key can still be selected.
    }
  }

  const blocked = hasUnsavedChanges || setConfig.isPending
  return (
    <>
      {config ? (
        <>
          <div className="flex items-center gap-3 rounded-xl border p-3">
            <p className="min-w-0 flex-1 text-sm leading-[21px] font-semibold">
              {config.source === 'GENERATED' ? 'Tệp .seb hệ thống tạo' : 'Tệp .seb tải lên'}
              <span className="block text-xs leading-[18px] font-normal text-muted-foreground">
                {formatTimeDay(config.createdAt)}
              </span>
            </p>
            <Button
              type="button"
              variant="outline"
              size="s"
              className="border-input bg-surface"
              onClick={() => {
                setFailed(null)
                downloadSebConfig(exam.id).catch(setFailed)
              }}
            >
              Tải về
            </Button>
          </div>
          <div>
            <div className="mb-1 flex items-center justify-between">
              <p className="text-sm leading-[21px] font-semibold">Config Key</p>
              <Button
                type="button"
                variant="ghost"
                size="s"
                onClick={() => void copy(config.configKey)}
              >
                {copied ? <Check aria-hidden /> : <Copy aria-hidden />}
                {copied ? 'Đã sao chép' : 'Sao chép'}
              </Button>
            </div>
            <code className="block rounded-lg bg-subtle p-2.5 text-xs leading-5 break-all">
              {config.configKey}
            </code>
          </div>
          <p className="text-[13px] leading-5 text-muted-foreground">
            Mở kỳ thi trên máy thi bằng tệp này. Thí sinh không tải được tệp từ hệ thống.
          </p>
        </>
      ) : (
        <p className="text-[13px] leading-5 text-muted-foreground">
          Tệp .seb và Config Key được tạo khi bạn lưu.
        </p>
      )}
      {isLocked(exam) || !owner ? null : (
        <div className="flex flex-wrap gap-2">
          {config ? (
            <Button
              type="button"
              variant="outline"
              size="s"
              className="border-input bg-surface"
              disabled={blocked}
              onClick={() => void send(null)}
            >
              Tạo lại tệp
            </Button>
          ) : null}
          <Button
            type="button"
            variant="outline"
            size="s"
            className="border-input bg-surface"
            disabled={blocked}
            onClick={() => input.current?.click()}
          >
            Dùng tệp của tôi
          </Button>
          <input
            ref={input}
            type="file"
            accept=".seb"
            hidden
            onChange={(event) => {
              const file = event.target.files?.[0]
              event.target.value = '' // the same file can be picked again after a change
              if (file) void send(file)
            }}
          />
          {hasUnsavedChanges ? (
            <p className="w-full text-[13px] leading-5 text-muted-foreground">
              Lưu thay đổi trước khi đổi tệp.
            </p>
          ) : null}
        </div>
      )}
      {failed ? (
        <p role="alert" className="text-[13px] leading-5 text-destructive">
          {examError(failed)}
        </p>
      ) : null}
    </>
  )
}

function Summary({ exam }: { exam: AuthoringExam }) {
  const rows: [label: string, value: string][] = [
    ['Số câu hỏi', String(exam.questionCount)],
    ['Tổng điểm', formatPoints(exam.totalPoints)],
    ['Thí sinh', String(exam.candidateCount)],
    ['Lượt làm', String(exam.attemptCount)],
  ]
  if (exam.resultsPublishedAt && !exam.publishOnSubmit) {
    rows.push(['Công bố điểm', formatTimeDay(exam.resultsPublishedAt)])
  }
  return (
    <FormCard title="Tóm tắt">
      <dl className="flex flex-col gap-2 text-sm leading-[21px]">
        {rows.map(([label, value]) => (
          <div key={label} className="flex justify-between gap-4">
            <dt className="text-muted-foreground">{label}</dt>
            <dd className="font-semibold">{value}</dd>
          </div>
        ))}
      </dl>
    </FormCard>
  )
}
