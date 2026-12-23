import { useEffect, useId, useRef, useState } from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { useEditor, type JSONContent } from '@tiptap/react'
import { CircleAlert, CircleCheck, Eye } from 'lucide-react'
import { useForm } from 'react-hook-form'

import { AttachmentsEditor } from '@/features/attachments/AttachmentsEditor'
import { Breadcrumb } from '@/components/app/Breadcrumb'
import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { FormField } from '@/features/auth/FormField'
import { coursePreviewQuery } from '@/features/authoring/api'
import { PreviewOverlay } from '@/features/authoring/CoursePreview'
import { updatedLabel } from '@/features/authoring/format'
import { LeaveGuard } from '@/features/authoring/LeaveGuard'
import { LessonPreview } from '@/features/authoring/LessonPreview'
import { outlineQuery, type Outline } from '@/features/authoring/outline/api'
import { LESSON_TYPES, lessonNumbers } from '@/features/authoring/outline/format'
import { SaveFailedToast } from '@/features/authoring/SaveFailedToast'
import { usePreview } from '@/features/authoring/use-preview'
import { useSaveFailure } from '@/features/authoring/use-save-failure'
import { courseSummaryQuery } from '@/features/learners/api'
import { ContentSkeleton, LoadFailed } from '@/features/lesson/LessonStates'
import { ApiError } from '@/lib/problem'
import { cn } from '@/lib/utils'

import { authoringLessonQuery, useSaveLesson, type LessonPatch, type LoadedLesson } from './api'
import { ADD_BUTTON_ID, CheckpointEditor, type Asking } from './checkpoints/CheckpointEditor'
import {
  inOrder,
  isSameList,
  timeProblems,
  toInput,
  videoLength,
  type Checkpoint,
} from './checkpoints/draft'
import { QuestionPanel } from './checkpoints/QuestionPanel'
import { bodyOf, extensions, fingerprint, toEditorContent } from './extensions'
import { lessonSchema, toPatch, toValues, type LessonValues } from './form'
import { LessonSettings } from './LessonSettings'
import { LessonTree } from './LessonTree'
import {
  checkQuiz,
  isSameQuiz,
  toForm,
  toInput as toQuizInput,
  totalPoints,
  type QuizErrors,
  type QuizForm,
} from './quiz/draft'
import { QuizEditor, type QuizTab } from './quiz/QuizEditor'
import { TextEditor } from './TextEditor'
import { SlidesPanel } from './slides/SlidesPanel'
import { useSlideUpload } from './slides/useSlideUpload'
import { useVideoUpload } from './video/useVideoUpload'
import { videoMinutes } from './video/minutes'
import { VideoPanel } from './video/VideoPanel'

/** Someone else saved the lesson first. */
const isConflict = (error: Error | null) =>
  error instanceof ApiError && error.code === 'PRECONDITION_FAILED'

/** SCR-I04 Soạn bài (UC-16 steps 2 and 4). Figma 318:19455; other types than text 336:14671. */
export function EditLessonPage({ lessonId }: { lessonId: string }) {
  const query = useQuery(authoringLessonQuery(lessonId))
  const courseId = query.data?.lesson.courseId
  const outline = useQuery({ ...outlineQuery(courseId ?? ''), enabled: courseId !== undefined })
  const course = useQuery({
    ...courseSummaryQuery(courseId ?? ''),
    enabled: courseId !== undefined,
  })
  if (query.data && outline.data) {
    return (
      <Editor
        // A new reading (after a conflict) starts the form again.
        key={query.dataUpdatedAt}
        initial={query.data}
        outline={outline.data}
        locked={course.data?.publishRequest?.status === 'PENDING'}
        reload={() => void query.refetch()}
        reloading={query.isFetching}
      />
    )
  }
  const error = query.error ?? outline.error
  if (!error) return <ContentSkeleton />
  return error instanceof ApiError && [400, 404].includes(error.status) ? (
    <EmptyState
      title="Không tìm thấy bài học"
      description="Bài học không tồn tại, đã bị xóa, đang lưu trữ hoặc bạn không phụ trách khóa này."
      action={
        <Button asChild size="m">
          <Link to="/teach/courses">Khóa học của tôi</Link>
        </Button>
      }
    />
  ) : (
    <LoadFailed onRetry={() => void (query.data ? outline.refetch() : query.refetch())} />
  )
}

type VideoField = 'video' | 'publishedVideo'

function Editor({
  initial,
  outline,
  locked,
  reload,
  reloading,
}: {
  initial: LoadedLesson
  outline: Outline
  /** The course waits for its owner to publish it: nothing can be saved (22/12/2026). */
  locked: boolean
  reload: () => void
  reloading: boolean
}) {
  const uid = useId()
  const [{ lesson, etag }, setLoaded] = useState(initial)
  const isText = lesson.type === 'TEXT'
  const save = useSaveLesson(lesson)
  const form = useForm<LessonValues>({
    resolver: zodResolver(lessonSchema),
    defaultValues: toValues(lesson),
  })
  /** Fingerprints of the text now and as last saved. */
  const [text, setText] = useState('')
  const [savedText, setSavedText] = useState('')
  const editor = useEditor({
    extensions,
    content: toEditorContent(lesson.body, lesson.imageUrls),
    editorProps: { attributes: { class: 'lesson-editor', 'aria-label': 'Nội dung bài học' } },
    onCreate: ({ editor: e }) => {
      setText(fingerprint(bodyOf(e)))
      setSavedText(fingerprint(bodyOf(e)))
    },
    onUpdate: ({ editor: e }) => setText(fingerprint(bodyOf(e))),
  })
  const textChanged = isText && text !== savedText
  // The in-video questions, saved with the lesson.
  const [tab, setTab] = useState<'video' | 'questions'>('video')
  const [checkpoints, setCheckpoints] = useState(lesson.checkpoints)
  const [asking, setAsking] = useState<Asking | null>(null)
  const [panelDirty, setPanelDirty] = useState(false)
  const [unfinished, setUnfinished] = useState(false)
  const checkpointsChanged = !isSameList(checkpoints, lesson.checkpoints)
  const problems = timeProblems(checkpoints, videoLength(lesson)).size
  // The settings and questions of a quiz, saved with the lesson too.
  const [quizTab, setQuizTab] = useState<QuizTab>('settings')
  const [savedQuiz, setSavedQuiz] = useState(() => (lesson.quiz ? toForm(lesson.quiz) : null))
  const [quiz, setQuiz] = useState(savedQuiz)
  const [quizErrors, setQuizErrors] = useState<QuizErrors>({})
  const quizChanged = quiz !== null && savedQuiz !== null && !isSameQuiz(quiz, savedQuiz)
  function closePanel() {
    setAsking(null)
    setPanelDirty(false)
    setUnfinished(false)
    setTimeout(() => document.getElementById(ADD_BUTTON_ID)?.focus({ preventScroll: true }))
  }
  const isDirty =
    form.formState.isDirty || textChanged || checkpointsChanged || panelDirty || quizChanged
  /** The video is saved by itself; what is typed in the form stays, and so does its ETag. */
  function showVideo({ video, publishedVideo }: Pick<LoadedLesson['lesson'], VideoField>) {
    setLoaded((now) => ({ ...now, lesson: { ...now.lesson, video, publishedVideo } }))
  }
  const upload = useVideoUpload(lesson, showVideo)
  const slideUpload = useSlideUpload(lesson)
  const sending = upload.running ? 'Video' : slideUpload.running ? 'Tệp trình chiếu' : null
  const preview = usePreview()
  const { failure, clear, showInvalid, showError } = useSaveFailure()
  const [notice, setNotice] = useState<string | null>(null)

  const submit = form.handleSubmit((values) => {
    if (save.isPending) return
    setNotice(null)
    clear()
    if (panelDirty) {
      setTab('questions')
      setUnfinished(true)
      return
    }
    if (checkpointsChanged && problems > 0) {
      setTab('questions')
      return showInvalid({
        checkpoints: {
          type: 'time',
          message: `Có ${problems} mốc câu hỏi sai thời điểm. Dời hoặc xóa các mốc đó.`,
        },
      })
    }
    if (quiz && quizChanged) {
      const found = checkQuiz(quiz)
      setQuizErrors(found)
      const [first] = Object.keys(found)
      if (first) {
        setQuizTab(first === 'slots' ? 'questions' : 'settings')
        return showInvalid(
          Object.fromEntries(
            Object.entries(found).map(([field, message]) => [field, { type: 'quiz', message }]),
          ),
        )
      }
    }
    if (asking) closePanel()
    const body = textChanged ? bodyOf(editor) : undefined
    const sent = form.getValues()
    const patch: LessonPatch = {
      ...toPatch(lesson, values),
      ...(body && { body: body as LessonPatch['body'] }),
      ...(checkpointsChanged && { checkpoints: toInput(checkpoints) }),
      ...(quiz && quizChanged && { quiz: toQuizInput(quiz) }),
    }
    if (Object.keys(patch).length === 0) {
      form.reset(toValues(lesson)) // only spaces, say
      return
    }
    save.mutate(
      { patch, etag },
      {
        onSuccess: (next) => {
          setLoaded(next)
          const typed = form.getValues()
          form.reset(toValues(next.lesson))
          // What was typed while saving stays, still to save.
          for (const name of Object.keys(typed) as (keyof LessonValues)[]) {
            if (typed[name] !== sent[name]) form.setValue(name, typed[name], { shouldDirty: true })
          }
          if (body) setSavedText(fingerprint(body))
          setCheckpoints((now) => (now === checkpoints ? next.lesson.checkpoints : now))
          if (next.lesson.quiz) {
            const kept = toForm(next.lesson.quiz)
            setSavedQuiz(kept)
            setQuiz((now) => (now === quiz ? kept : now))
          }
          setNotice(isText ? 'Đã lưu nháp.' : 'Đã lưu thay đổi.')
        },
        onError: (error) => {
          preview.close()
          // A conflict has its own notice, at the top, with the way out of it.
          if (isConflict(error)) return window.scrollTo({ top: 0 })
          if (error instanceof ApiError && error.fieldErrors('prerequisiteLessonId').length) {
            form.setError('prerequisiteLessonId', {
              message: 'Bài điều kiện phải đứng trước bài này.',
            })
          }
          if (error instanceof ApiError && error.fieldErrors('body').length) {
            return showError(error, 'Nội dung quá dài hoặc có định dạng không được hỗ trợ.')
          }
          if (error instanceof ApiError && error.code === 'QUIZ_HAS_ATTEMPTS') {
            setQuizTab('questions')
          }
          if (lesson.type === 'QUIZ' && error instanceof ApiError) {
            if (error.code === 'QUESTION_NOT_ELIGIBLE') {
              return showError(error, 'Có câu hỏi vừa ngưng dùng. Bỏ câu đó khỏi quiz rồi lưu lại.')
            }
            if (error.code === 'QUESTION_ALREADY_USED') {
              return showError(error, 'Một câu hỏi chỉ thêm vào quiz được một lần.')
            }
          }
          showError(error)
        },
      },
    )
  }, showInvalid)

  // Ctrl+S from anywhere on the page.
  const latest = useRef({ submit, isDirty })
  useEffect(() => {
    latest.current = { submit, isDirty: isDirty && !locked }
  })
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (!(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== 's') return
      event.preventDefault()
      if (latest.current.isDirty) void latest.current.submit()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])

  const chapter = outline.modules.findIndex((m) => m.lessons.some((l) => l.id === lesson.id))
  const number = lessonNumbers(outline).get(lesson.id)
  const { title: titleError } = form.formState.errors
  const saveText = isText ? 'Lưu nháp' : 'Lưu thay đổi'

  return (
    <form noValidate onSubmit={(e) => void submit(e)}>
      <SaveFailedToast failure={failure} title="Chưa lưu được bài học" onClose={clear} />
      <LeaveGuard
        isDirty={() => isDirty || sending !== null}
        of="bài học"
        loses={
          sending
            ? `${sending} đang tải lên sẽ bị hủy${isDirty ? ', các thay đổi chưa lưu sẽ mất' : ''}.`
            : undefined
        }
      />
      {preview.isOpen ? (
        <LessonPreviewOverlay
          courseId={lesson.courseId}
          lessonId={lesson.id}
          title={form.getValues('title')}
          checkpoints={lesson.type === 'VIDEO' ? checkpoints : undefined}
          body={isText ? bodyOf(editor) : undefined}
          quiz={quiz && Object.keys(checkQuiz(quiz)).length === 0 ? quiz : undefined}
          notice={
            isDirty ? 'Có thay đổi chưa lưu, người học chưa thấy.' : 'Đây là bài như đã lưu.'
          }
          onBack={preview.back}
        />
      ) : null}
      <Breadcrumb
        parent={[
          <Link to="/teach/courses">Khóa học của tôi</Link>,
          <Link to="/teach/courses/$courseId/content" params={{ courseId: lesson.courseId }}>
            {outline.courseTitle}
          </Link>,
        ]}
        current="Soạn bài"
      />
      <div className="flex flex-wrap items-start justify-between gap-x-4">
        <PageHeader
          title={number ? `Bài ${number} · ${lesson.title}` : lesson.title}
          description={[
            LESSON_TYPES[lesson.type].label,
            chapter >= 0 && `Chương ${chapter + 1}: ${outline.modules[chapter].title}`,
            lesson.savedAt && `Lưu nội dung ${updatedLabel(lesson.savedAt)}`,
          ]
            .filter(Boolean)
            .join(' · ')}
        />
        <div className="mb-6 flex flex-wrap items-center gap-3">
          <p role="status" className="flex items-center gap-1.5 text-[13px] text-success">
            {notice && !isDirty ? (
              <>
                <CircleCheck aria-hidden className="size-4" />
                {notice}
              </>
            ) : null}
          </p>
          <Button
            id={preview.buttonId}
            type="button"
            variant="outline"
            size="m"
            className="border-input bg-surface"
            onClick={preview.open}
          >
            <Eye aria-hidden />
            Xem trước
          </Button>
          <Button
            type="submit"
            size="m"
            title="Ctrl+S"
            disabled={save.isPending || !isDirty || locked}
          >
            {save.isPending ? 'Đang lưu…' : saveText}
          </Button>
        </div>
      </div>
      {locked ? (
        <Alert role="note" variant="warning" className="mb-5">
          <CircleAlert />
          <AlertDescription className="text-[13px] leading-5">
            <strong className="block font-semibold">Khóa học đang chờ duyệt xuất bản</strong>
            Bài học chưa sửa được đến khi yêu cầu được duyệt, bị từ chối hoặc được rút ở tab Nội
            dung của khóa.
          </AlertDescription>
        </Alert>
      ) : null}
      {isConflict(save.error) ? (
        <Alert variant="warning" className="mb-5">
          <CircleAlert />
          <AlertDescription className="flex flex-wrap items-center gap-x-4 gap-y-2 text-[13px] leading-5">
            Bài học vừa được sửa ở nơi khác nên chưa lưu được. Tải bản mới nhất sẽ bỏ những gì bạn
            vừa sửa; hãy sao chép lại trước nếu cần.
            <Button
              type="button"
              variant="outline"
              size="s"
              className="bg-surface"
              disabled={reloading}
              onClick={reload}
            >
              Tải bản mới nhất
            </Button>
          </AlertDescription>
        </Alert>
      ) : null}
      <div
        className={cn(
          'grid items-start gap-5',
          asking && tab === 'questions'
            ? 'lg:grid-cols-[minmax(0,1fr)_340px] xl:grid-cols-[230px_minmax(0,1fr)_360px]'
            : 'lg:grid-cols-[minmax(0,1fr)_290px] xl:grid-cols-[250px_minmax(0,1fr)_290px]',
        )}
      >
        <LessonTree outline={outline} />
        <section
          aria-label="Nội dung"
          className="flex min-w-0 flex-col gap-4 rounded-2xl border bg-card p-6"
        >
          <FormField id={`${uid}-title`} label="Tên bài học" error={titleError?.message}>
            <Input
              id={`${uid}-title`}
              aria-invalid={Boolean(titleError)}
              aria-describedby={titleError ? `${uid}-title-error` : undefined}
              {...form.register('title')}
            />
          </FormField>
          {isText ? (
            <TextEditor editor={editor} lessonId={lesson.id} />
          ) : lesson.type === 'VIDEO' ? (
            <>
              <div className="self-start">
                <SegmentedControl
                  label="Nội dung bài video"
                  options={[
                    { value: 'video' as const, label: 'Video', content: 'Video' },
                    {
                      value: 'questions' as const,
                      label: 'Câu hỏi giữa video',
                      content: (
                        <>
                          Câu hỏi giữa video
                          <span className="ml-2 text-xs text-muted-foreground">
                            {checkpoints.length}
                          </span>
                        </>
                      ),
                    },
                  ]}
                  value={tab}
                  onChange={setTab}
                  itemClassName="px-3.5 text-sm font-medium"
                />
              </div>
              {tab === 'video' ? (
                <>
                  {problems > 0 ? (
                    <Alert variant="warning">
                      <CircleAlert />
                      <AlertDescription className="flex flex-wrap items-center gap-x-4 gap-y-2 text-[13px] leading-5">
                        Có {problems} mốc câu hỏi không hợp với video này.
                        <Button
                          type="button"
                          variant="outline"
                          size="s"
                          className="bg-surface"
                          onClick={() => setTab('questions')}
                        >
                          Xem các mốc
                        </Button>
                      </AlertDescription>
                    </Alert>
                  ) : null}
                  <VideoPanel
                    lesson={lesson}
                    upload={upload}
                    onVideo={(next, isReady) => {
                      showVideo(next)
                      const minutes = videoMinutes(next.video)
                      if (isReady && minutes && !form.getValues('estimatedMinutes')) {
                        form.setValue('estimatedMinutes', String(minutes), { shouldDirty: true })
                      }
                    }}
                  />
                </>
              ) : (
                <CheckpointEditor
                  lesson={lesson}
                  items={checkpoints}
                  onChange={setCheckpoints}
                  asking={asking}
                  onAsk={setAsking}
                />
              )}
            </>
          ) : lesson.quiz && quiz ? (
            <QuizEditor
              courseId={lesson.courseId}
              saved={lesson.quiz}
              quiz={quiz}
              errors={quizErrors}
              tab={quizTab}
              onTab={setQuizTab}
              onChange={(next) => {
                setQuiz(next)
                setQuizErrors({})
              }}
            />
          ) : (
            <SlidesPanel lesson={lesson} upload={slideUpload} />
          )}
          <div className="border-t pt-5">
            <AttachmentsEditor
              key={lesson.id}
              owner={{ lessonId: lesson.id }}
              initial={lesson.attachments}
              description="Người học tải về dưới nội dung bài; lưu ngay, không chờ xuất bản."
            />
          </div>
        </section>
        <LessonSettings
          form={form}
          lesson={lesson}
          outline={outline}
          hidden={asking !== null && tab === 'questions'}
        />
        {asking ? (
          <QuestionPanel
            key={asking.checkpoint?.id ?? asking.atMs}
            courseId={lesson.courseId}
            asking={asking}
            items={checkpoints}
            unfinished={unfinished}
            hidden={tab !== 'questions'}
            onDirty={setPanelDirty}
            onCancel={closePanel}
            onAttach={(attached) => {
              setCheckpoints((now) =>
                inOrder([...now.filter((c) => c.id !== attached.id), attached]),
              )
              closePanel()
            }}
          />
        ) : null}
      </div>
    </form>
  )
}

/** The learner's view with what is in the form now, saved or not; other lessons as saved. */
function LessonPreviewOverlay({
  courseId,
  lessonId,
  title,
  body,
  checkpoints,
  quiz,
  notice,
  onBack,
}: {
  courseId: string
  lessonId: string
  title: string
  body: JSONContent | undefined
  /** Of a video lesson. */
  checkpoints: Checkpoint[] | undefined
  /** Of a quiz, when it could be saved. */
  quiz: QuizForm | undefined
  notice: string
  onBack: () => void
}) {
  const query = useQuery(coursePreviewQuery(courseId))
  const [shownId, setShownId] = useState(lessonId)
  const asked = (checkpoints ?? []).filter((c) => c.isUsable)
  return (
    <PreviewOverlay notice={notice} onBack={onBack} action={null}>
      {query.data ? (
        <LessonPreview
          course={query.data}
          lessonId={shownId}
          onOpen={setShownId}
          change={(preview) =>
            shownId === lessonId
              ? {
                  ...preview,
                  quiz: quiz
                    ? {
                        ...toQuizInput(quiz).settings,
                        questionCount: quiz.slots.length,
                        totalPoints: totalPoints(quiz.slots),
                      }
                    : preview.quiz,
                  checkpointQuestions: asked.map(({ id, showExplanation, question }) => ({
                    checkpointId: id,
                    showExplanation,
                    question,
                  })),
                  lesson: {
                    ...preview.lesson,
                    title: title.trim() || preview.lesson.title,
                    body: body ? (body.content?.length ? body : null) : preview.lesson.body,
                    video: preview.lesson.video && {
                      ...preview.lesson.video,
                      checkpoints: asked
                        .filter((c) => c.atMs < preview.lesson.video!.durationMs)
                        .map(({ id, atMs, allowSkip }) => ({
                          id,
                          atMs,
                          allowSkip,
                          state: 'PENDING' as const,
                        })),
                    },
                  },
                }
              : preview
          }
        />
      ) : query.isError ? (
        <LoadFailed onRetry={() => void query.refetch()} />
      ) : (
        <ContentSkeleton />
      )}
    </PreviewOverlay>
  )
}
