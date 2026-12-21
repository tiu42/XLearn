import { useEffect, useId, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Check, CircleAlert, Plus, Search, X } from 'lucide-react'

import { Pill } from '@/components/app/course/Pill'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { Switch } from '@/components/ui/switch'
import { Textarea } from '@/components/ui/textarea'
import { FormField } from '@/features/auth/FormField'
import { formatTime } from '@/features/player/spans'
import { errorMessage } from '@/lib/problem'
import { cn } from '@/lib/utils'
import { uuid7 } from '@/lib/uuid'

import { checkpointQuestionsQuery, type QuestionChoice } from './api'
import type { Asking } from './CheckpointEditor'
import { TYPE_LABEL, type AskedType, type Checkpoint, type QuestionContent } from './draft'

const MAX_OPTIONS = 8
const SEARCH_DELAY_MS = 300

type Option = QuestionContent['options'][number]

const TRUE_FALSE: Option[] = [
  { id: 'o1', text: 'Đúng', isCorrect: true },
  { id: 'o2', text: 'Sai', isCorrect: false },
]

const BLANK: QuestionContent = {
  type: 'SINGLE',
  stem: '',
  options: [
    { id: 'o1', text: '', isCorrect: true },
    { id: 'o2', text: '', isCorrect: false },
  ],
  explanation: null,
}

/** The same question with another type, keeping what still makes sense. */
function withType(content: QuestionContent, type: AskedType): QuestionContent {
  if (type === content.type) return content
  if (type === 'TRUE_FALSE') return { ...content, type, options: TRUE_FALSE }
  if (content.type === 'TRUE_FALSE') return { ...content, type, options: BLANK.options }
  const right = content.options.findIndex((o) => o.isCorrect)
  return {
    ...content,
    type,
    options:
      type === 'SINGLE'
        ? content.options.map((o, i) => ({ ...o, isCorrect: i === Math.max(right, 0) }))
        : content.options,
  }
}

function newOption(options: Option[]): Option {
  let n = options.length + 1
  while (options.some((o) => o.id === `o${n}`)) n += 1
  return { id: `o${n}`, text: '', isCorrect: false }
}

const trimmed = (content: QuestionContent): QuestionContent => ({
  ...content,
  stem: content.stem.trim(),
  options: content.options.map((o) => ({ ...o, text: o.text.trim() })),
  explanation: content.explanation?.trim() || null,
})

type Errors = { stem?: string; options?: string; explanation?: string }

function check({ stem, options, explanation }: QuestionContent): Errors {
  const errors: Errors = {}
  if (!stem) errors.stem = 'Nhập câu hỏi.'
  else if (stem.length > 2000) errors.stem = 'Câu hỏi tối đa 2.000 ký tự.'
  if (options.some((o) => !o.text)) errors.options = 'Nhập đủ nội dung các đáp án hoặc bỏ bớt.'
  else if (options.some((o) => o.text.length > 500)) {
    errors.options = 'Mỗi đáp án tối đa 500 ký tự.'
  } else if (new Set(options.map((o) => o.text.toLowerCase())).size < options.length) {
    errors.options = 'Các đáp án phải khác nhau.'
  } else if (!options.some((o) => o.isCorrect)) errors.options = 'Chọn ít nhất một đáp án đúng.'
  if ((explanation?.length ?? 0) > 2000) errors.explanation = 'Giải thích tối đa 2.000 ký tự.'
  return errors
}

/**
 * The question of one checkpoint: written here or chosen from the course's bank (UC-16 2b;
 * Figma 336:15271). It takes the place of the settings and gives the checkpoint back.
 */
export function QuestionPanel({
  courseId,
  asking: { checkpoint, atMs },
  items,
  unfinished,
  hidden,
  onDirty,
  onCancel,
  onAttach,
}: {
  courseId: string
  asking: Asking
  /** The list, to tell which questions are taken. */
  items: Checkpoint[]
  /** Someone tried to save the lesson with this open. */
  unfinished: boolean
  hidden: boolean
  onDirty: (dirty: boolean) => void
  onCancel: () => void
  onAttach: (checkpoint: Checkpoint) => void
}) {
  const uid = useId()
  const panelRef = useRef<HTMLElement>(null)
  const start = checkpoint?.question ?? BLANK
  const attachText = checkpoint ? 'Cập nhật mốc' : 'Gắn vào mốc'
  const [source, setSource] = useState<'write' | 'bank'>('write')
  const [content, setContent] = useState(start)
  const [choice, setChoice] = useState<QuestionChoice | null>(null)
  const [showExplanation, setShowExplanation] = useState(checkpoint?.showExplanation ?? true)
  const [allowSkip, setAllowSkip] = useState(checkpoint?.allowSkip ?? true)
  const [errors, setErrors] = useState<Errors>({})
  const [noChoice, setNoChoice] = useState(false)
  // The bank's own version of an edited question is another choice: it drops the edits.
  const asInBank = checkpoint?.questionId && !checkpoint.isEdited ? checkpoint : null

  const dirty =
    JSON.stringify(content) !== JSON.stringify(start) ||
    choice !== null ||
    showExplanation !== (checkpoint?.showExplanation ?? true) ||
    allowSkip !== (checkpoint?.allowSkip ?? true)
  useEffect(() => onDirty(dirty), [dirty, onDirty])

  useEffect(() => {
    panelRef.current?.focus({ preventScroll: true })
    panelRef.current?.scrollIntoView({ block: 'nearest' })
  }, [])

  function change(next: QuestionContent) {
    setContent(next)
    setErrors({})
  }

  function attach() {
    const settings = { id: checkpoint?.id ?? uuid7(), atMs, showExplanation, allowSkip }
    if (source === 'bank') {
      if (!choice) {
        return asInBank ? onAttach({ ...asInBank, ...settings }) : setNoChoice(true)
      }
      return onAttach({
        ...settings,
        questionId: choice.questionId,
        question: choice.question,
        isEdited: false,
        isUsable: true,
        otherUses:
          choice.questionId === checkpoint?.questionId ? checkpoint.otherUses : choice.uses,
      })
    }
    const question = trimmed(content)
    const isChanged = JSON.stringify(question) !== JSON.stringify(start)
    const found = isChanged || !checkpoint ? check(question) : {}
    setErrors(found)
    if (Object.keys(found).length > 0) return
    onAttach({
      ...settings,
      questionId: checkpoint?.questionId ?? null,
      question,
      isEdited: isChanged || (checkpoint?.isEdited ?? true),
      isUsable: checkpoint?.isUsable ?? true,
      otherUses: checkpoint?.otherUses ?? 0,
    })
  }

  return (
    <aside
      ref={panelRef}
      tabIndex={-1}
      hidden={hidden}
      aria-labelledby={`${uid}-title`}
      className="flex flex-col gap-4 rounded-2xl border bg-card p-5 outline-none [&[hidden]]:hidden"
      onKeyDown={(event) => {
        // The page is a form: Enter in a field would save the lesson.
        if (event.key === 'Enter' && event.target instanceof HTMLInputElement) {
          event.preventDefault()
        }
      }}
    >
      <div className="flex items-center justify-between gap-2">
        <h2 id={`${uid}-title`} className="text-base leading-6 font-semibold">
          Câu hỏi tại {formatTime(atMs)}
        </h2>
        <Button type="button" variant="ghost" size="icon" aria-label="Đóng" onClick={onCancel}>
          <X aria-hidden />
        </Button>
      </div>
      <SegmentedControl
        label="Nguồn câu hỏi"
        options={[
          {
            value: 'write' as const,
            label: 'Soạn câu',
            content: checkpoint ? 'Sửa câu này' : 'Soạn câu mới',
          },
          { value: 'bank' as const, label: 'Chọn từ ngân hàng', content: 'Chọn từ ngân hàng' },
        ]}
        value={source}
        onChange={setSource}
        itemClassName="flex-1 px-3 text-[13px] font-medium whitespace-nowrap"
      />
      {source === 'write' ? (
        <>
          {checkpoint && !checkpoint.isUsable ? (
            <Note>Câu này đã ngưng dùng nên người học không gặp. Hãy chọn câu khác.</Note>
          ) : checkpoint && checkpoint.otherUses > 0 ? (
            <Note>
              Câu này còn dùng ở {checkpoint.otherUses} nơi khác (bài học hoặc kỳ thi). Khi xuất
              bản, nội dung sửa ở đây áp dụng cho cả những nơi đó.
            </Note>
          ) : null}
          <Write
            content={content}
            errors={errors}
            // Its answers so far belong to the type it has.
            typeLocked={Boolean(checkpoint?.questionId)}
            onChange={change}
          />
        </>
      ) : (
        <Bank
          courseId={courseId}
          taken={new Map(
            items.filter((i) => i.id !== checkpoint?.id).map((i) => [i.questionId, i.atMs]),
          )}
          keptId={asInBank?.questionId ?? null}
          editedId={checkpoint?.isEdited ? checkpoint.questionId : null}
          choice={choice}
          onChoose={(next) => {
            setChoice(next)
            setNoChoice(false)
          }}
        />
      )}
      <div className="flex flex-col gap-3 border-t pt-4">
        <Toggle
          title="Hiện giải thích"
          description="Sau khi người học trả lời."
          checked={showExplanation}
          onChange={setShowExplanation}
        />
        <Toggle
          title="Cho phép bỏ qua"
          description="Tắt thì phải trả lời mới xem tiếp được."
          checked={allowSkip}
          onChange={setAllowSkip}
        />
      </div>
      {unfinished ? (
        <Note alert>Bấm “{attachText}” hoặc “Hủy” trước khi lưu bài.</Note>
      ) : noChoice ? (
        <Note alert>Chọn một câu hỏi trong danh sách.</Note>
      ) : null}
      <div className="flex justify-end gap-2">
        <Button
          type="button"
          variant="outline"
          size="s"
          className="border-input bg-surface"
          onClick={onCancel}
        >
          Hủy
        </Button>
        <Button type="button" size="s" onClick={attach}>
          {attachText}
        </Button>
      </div>
    </aside>
  )
}

function Note({ children, alert = false }: { children: React.ReactNode; alert?: boolean }) {
  return (
    <Alert variant="warning" role={alert ? 'alert' : 'note'}>
      <CircleAlert />
      <AlertDescription className="text-[13px] leading-5">{children}</AlertDescription>
    </Alert>
  )
}

function Toggle({
  title,
  description,
  checked,
  onChange,
}: {
  title: string
  description: string
  checked: boolean
  onChange: (checked: boolean) => void
}) {
  const id = useId()
  return (
    <div className="flex items-start justify-between gap-4">
      <div>
        <label htmlFor={id} className="text-sm leading-[21px] font-semibold">
          {title}
        </label>
        <p id={`${id}-about`} className="text-[13px] leading-5 text-muted-foreground">
          {description}
        </p>
      </div>
      <Switch
        id={id}
        aria-describedby={`${id}-about`}
        checked={checked}
        onCheckedChange={onChange}
        className="mt-0.5"
      />
    </div>
  )
}

function Write({
  content,
  errors,
  typeLocked,
  onChange,
}: {
  content: QuestionContent
  errors: Errors
  typeLocked: boolean
  onChange: (content: QuestionContent) => void
}) {
  const uid = useId()
  const { type, options } = content
  const fixed = type === 'TRUE_FALSE'
  const setOption = (id: string, change: Partial<Option>) =>
    onChange({ ...content, options: options.map((o) => (o.id === id ? { ...o, ...change } : o)) })

  return (
    <>
      <FormField
        id={`${uid}-type`}
        label="Loại câu"
        hint={typeLocked ? 'Câu đã có trong ngân hàng không đổi loại được.' : undefined}
      >
        <Select
          id={`${uid}-type`}
          value={type}
          disabled={typeLocked}
          onChange={(event) => onChange(withType(content, event.target.value as AskedType))}
        >
          {Object.entries(TYPE_LABEL).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </Select>
      </FormField>
      <FormField id={`${uid}-stem`} label="Câu hỏi" error={errors.stem}>
        <Textarea
          id={`${uid}-stem`}
          className="min-h-20"
          value={content.stem}
          aria-invalid={Boolean(errors.stem)}
          aria-describedby={errors.stem ? `${uid}-stem-error` : undefined}
          onChange={(event) => onChange({ ...content, stem: event.target.value })}
        />
      </FormField>
      <fieldset
        className="flex flex-col gap-2"
        aria-describedby={errors.options ? `${uid}-options-error` : undefined}
      >
        <legend className="mb-1.5 text-sm leading-[21px] font-semibold">
          Đáp án{' '}
          <span className="text-[13px] font-normal text-muted-foreground">
            · {type === 'MULTI' ? 'đánh dấu mọi đáp án đúng' : 'đánh dấu đáp án đúng'}
          </span>
        </legend>
        {options.map((option, index) => (
          <div key={option.id} className="flex items-center gap-2">
            <input
              type={type === 'MULTI' ? 'checkbox' : 'radio'}
              name={`${uid}-right`}
              aria-label={`Đáp án ${index + 1} là đáp án đúng`}
              className="size-[18px] shrink-0 accent-primary"
              checked={option.isCorrect}
              onChange={(event) =>
                type === 'MULTI'
                  ? setOption(option.id, { isCorrect: event.target.checked })
                  : onChange({
                      ...content,
                      options: options.map((o) => ({ ...o, isCorrect: o.id === option.id })),
                    })
              }
            />
            {fixed ? (
              <span className="text-sm leading-10">{option.text}</span>
            ) : (
              <>
                <Input
                  className="h-10"
                  aria-label={`Đáp án ${index + 1}`}
                  placeholder={`Đáp án ${index + 1}`}
                  value={option.text}
                  onChange={(event) => setOption(option.id, { text: event.target.value })}
                />
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label={`Bỏ đáp án ${index + 1}`}
                  disabled={options.length <= 2}
                  onClick={() =>
                    onChange({ ...content, options: options.filter((o) => o.id !== option.id) })
                  }
                >
                  <X aria-hidden />
                </Button>
              </>
            )}
          </div>
        ))}
        {errors.options ? (
          <p
            id={`${uid}-options-error`}
            role="alert"
            className="text-[13px] leading-5 text-destructive"
          >
            {errors.options}
          </p>
        ) : null}
        {fixed || options.length >= MAX_OPTIONS ? null : (
          <Button
            type="button"
            variant="ghost"
            size="s"
            className="self-start"
            onClick={() => onChange({ ...content, options: [...options, newOption(options)] })}
          >
            <Plus aria-hidden />
            Thêm đáp án
          </Button>
        )}
      </fieldset>
      <FormField
        id={`${uid}-why`}
        label="Giải thích (không bắt buộc)"
        error={errors.explanation}
      >
        <Textarea
          id={`${uid}-why`}
          className="min-h-20"
          value={content.explanation ?? ''}
          aria-invalid={Boolean(errors.explanation)}
          aria-describedby={errors.explanation ? `${uid}-why-error` : undefined}
          onChange={(event) => onChange({ ...content, explanation: event.target.value || null })}
        />
      </FormField>
    </>
  )
}

function Bank({
  courseId,
  taken,
  keptId,
  editedId,
  choice,
  onChoose,
}: {
  courseId: string
  /** Questions of the other checkpoints, and where they are. */
  taken: Map<string | null, number>
  /** The question asked now, as the bank has it. */
  keptId: string | null
  /** The question asked now, when its text was changed here. */
  editedId: string | null
  choice: QuestionChoice | null
  onChoose: (choice: QuestionChoice) => void
}) {
  const uid = useId()
  const [typed, setTyped] = useState('')
  const [q, setQ] = useState('')
  const [topicId, setTopicId] = useState('')
  useEffect(() => {
    const timer = window.setTimeout(() => setQ(typed.trim()), SEARCH_DELAY_MS)
    return () => window.clearTimeout(timer)
  }, [typed])
  const query = useQuery(checkpointQuestionsQuery(courseId, q, topicId))
  const found = query.data
  const selectedId = choice?.questionId ?? keptId

  return (
    <>
      <div className="relative">
        <Search
          aria-hidden
          className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-muted-foreground"
        />
        <Input
          type="search"
          aria-label="Tìm câu hỏi"
          placeholder="Tìm câu hỏi…"
          className="pl-10"
          maxLength={200}
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
        />
      </div>
      {found?.topics.length ? (
        <FormField id={`${uid}-topic`} label="Topic">
          <Select
            id={`${uid}-topic`}
            value={topicId}
            onChange={(event) => setTopicId(event.target.value)}
          >
            <option value="">Tất cả topic</option>
            {found.topics.map((topic) => (
              <option key={topic.id} value={topic.id}>
                {topic.name}
              </option>
            ))}
          </Select>
        </FormField>
      ) : null}
      <p className="text-[13px] leading-5 text-muted-foreground">
        Câu đã duyệt của khóa, loại 1 đáp án, nhiều đáp án hoặc đúng/sai.
      </p>
      {query.isError ? (
        <div className="flex flex-col items-start gap-2">
          <p role="alert" className="text-[13px] leading-5 text-destructive">
            {errorMessage(query.error)}
          </p>
          <Button type="button" variant="outline" size="s" onClick={() => void query.refetch()}>
            Thử lại
          </Button>
        </div>
      ) : !found ? (
        <p role="status" className="text-[13px] leading-5 text-muted-foreground">
          Đang tải câu hỏi…
        </p>
      ) : found.items.length === 0 ? (
        <p role="status" className="text-[13px] leading-5 text-muted-foreground">
          {q || topicId
            ? 'Không có câu hỏi phù hợp.'
            : 'Khóa chưa có câu hỏi dùng được. Hãy soạn câu mới.'}
        </p>
      ) : (
        <div
          role="radiogroup"
          aria-label="Câu hỏi trong ngân hàng"
          className="-mx-1 flex max-h-[420px] flex-col gap-2 overflow-y-auto p-1"
        >
          {found.items.map((item) => (
            <Choice
              key={item.questionId}
              name={`${uid}-choice`}
              item={item}
              selected={item.questionId === selectedId}
              takenAt={taken.get(item.questionId)}
              isEdited={item.questionId === editedId}
              onSelect={() => onChoose(item)}
            />
          ))}
          {found.totalCount > found.items.length ? (
            <p className="px-1 text-[13px] leading-5 text-muted-foreground">
              Còn {found.totalCount - found.items.length} câu nữa. Tìm kiếm để thu hẹp.
            </p>
          ) : null}
        </div>
      )}
    </>
  )
}

function Choice({
  name,
  item: { question },
  selected,
  takenAt,
  isEdited,
  onSelect,
}: {
  name: string
  item: QuestionChoice
  selected: boolean
  takenAt: number | undefined
  isEdited: boolean
  onSelect: () => void
}) {
  const disabled = takenAt !== undefined
  return (
    <label
      className={cn(
        'flex cursor-pointer flex-col gap-2 rounded-xl border p-3.5 has-focus-visible:ring-3 has-focus-visible:ring-ring/50',
        selected && 'border-primary bg-primary/5',
        disabled && 'cursor-not-allowed opacity-60',
      )}
    >
      <span className="flex flex-wrap items-center gap-2">
        <input
          type="radio"
          name={name}
          className="size-4 accent-primary outline-none"
          checked={selected}
          disabled={disabled}
          onChange={onSelect}
        />
        <Pill>{TYPE_LABEL[question.type]}</Pill>
        {disabled ? (
          <span className="text-xs text-muted-foreground">
            Đang dùng ở mốc {formatTime(takenAt)}
          </span>
        ) : isEdited ? (
          <span className="text-xs text-muted-foreground">Bản gốc của câu đang sửa</span>
        ) : null}
      </span>
      <span className="text-[13px] leading-5 whitespace-pre-line wrap-anywhere">
        {question.stem}
      </span>
      {selected ? (
        <span className="flex flex-col gap-1">
          {question.options.map((option) => (
            <span
              key={option.id}
              className={cn(
                'flex items-start gap-1.5 text-[13px] leading-5 wrap-anywhere',
                option.isCorrect ? 'text-success' : 'text-muted-foreground',
              )}
            >
              <span className="flex h-5 w-4 shrink-0 items-center">
                {option.isCorrect ? <Check aria-label="Đáp án đúng:" className="size-3.5" /> : null}
              </span>
              {option.text}
            </span>
          ))}
        </span>
      ) : null}
    </label>
  )
}
