import { useId, useState, type FormEvent } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { CircleAlert } from 'lucide-react'

import { Pill } from '@/components/app/course/Pill'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogBody,
  DialogClose,
  DialogContent,
  DialogFooter,
} from '@/components/ui/dialog'
import { Switch } from '@/components/ui/switch'
import { formatTime } from '@/features/player/spans'
import { questionQuery, type QuestionContent } from '@/features/question-bank/api'
import {
  BLANK,
  check,
  trimmed,
  withType,
  type ContentErrors,
} from '@/features/question-bank/content'
import { ContentFields } from '@/features/question-bank/ContentFields'
import { PickQuestionsDialog } from '@/features/question-bank/PickQuestionsDialog'
import { uuid7 } from '@/lib/uuid'

import { TYPE_LABEL, type AskedType, type Checkpoint } from './draft'

type Settings = Pick<Checkpoint, 'showExplanation' | 'allowSkip'>

type DialogProps = {
  /** The checkpoint changed, or null for a new one. */
  checkpoint: Checkpoint | null
  atMs: number
  onAttach: (checkpoint: Checkpoint) => void
  onClose: () => void
}

const settingsOf = (checkpoint: Checkpoint | null): Settings => ({
  showExplanation: checkpoint?.showExplanation ?? true,
  allowSkip: checkpoint?.allowSkip ?? true,
})

/** As the fields of the question bank take it. */
const toContent = ({ stem, options, explanation }: Checkpoint['question']): QuestionContent => ({
  stem,
  options,
  explanation,
  acceptedAnswers: [],
})

/** The question of a checkpoint, written here. It goes to the bank when the lesson is published. */
export function WriteCheckpointDialog({ checkpoint, atMs, onAttach, onClose }: DialogProps) {
  const [start] = useState(() => (checkpoint ? toContent(checkpoint.question) : BLANK))
  const startType = checkpoint?.question.type ?? 'SINGLE'
  const [type, setType] = useState<AskedType>(startType)
  const [content, setContent] = useState(start)
  const [settings, setSettings] = useState(() => settingsOf(checkpoint))
  const [errors, setErrors] = useState<ContentErrors>({})

  function submit(event: FormEvent) {
    event.preventDefault()
    event.stopPropagation() // React would send the form of the page under the dialog too
    const sent = trimmed(content)
    const isChanged =
      type !== startType || JSON.stringify(sent) !== JSON.stringify(trimmed(start))
    const found = isChanged || !checkpoint ? check(type, sent) : {}
    setErrors(found)
    if (Object.keys(found).length) return
    const { stem, options, explanation } = sent
    onAttach({
      ...settings,
      id: checkpoint?.id ?? uuid7(),
      atMs,
      questionId: checkpoint?.questionId ?? null,
      question: { type, stem, options, explanation },
      isEdited: isChanged || (checkpoint?.isEdited ?? true),
      isUsable: checkpoint?.isUsable ?? true,
      otherUses: checkpoint?.otherUses ?? 0,
    })
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        title={`${checkpoint ? 'Sửa câu hỏi' : 'Câu hỏi mới'} tại ${formatTime(atMs)}`}
        className="w-[720px]"
      >
        <form noValidate className="flex min-h-0 flex-col" onSubmit={submit}>
          <DialogBody>
            {checkpoint ? null : (
              <p className="text-[13px] leading-5 text-muted-foreground">
                Câu được đưa vào ngân hàng câu hỏi khi khóa học được xuất bản.
              </p>
            )}
            {checkpoint && !checkpoint.isUsable ? (
              <Note>Câu này đã ngưng dùng nên người học không gặp. Hãy đổi sang câu khác.</Note>
            ) : checkpoint && checkpoint.otherUses > 0 ? (
              <Note>
                Câu này còn dùng ở {checkpoint.otherUses} nơi khác (bài học hoặc kỳ thi). Khi xuất
                bản, nội dung sửa ở đây áp dụng cho cả những nơi đó.
              </Note>
            ) : null}
            {checkpoint?.questionId ? (
              // Its answers so far belong to the type it has.
              <p className="flex flex-wrap items-center gap-2 text-[13px] leading-5 text-muted-foreground">
                <Pill>{TYPE_LABEL[type]}</Pill>
                Câu đã có trong ngân hàng không đổi loại được.
              </p>
            ) : (
              <SegmentedControl<AskedType>
                label="Loại câu"
                options={(Object.keys(TYPE_LABEL) as AskedType[]).map((value) => ({
                  value,
                  label: TYPE_LABEL[value],
                  content: TYPE_LABEL[value],
                }))}
                value={type}
                onChange={(next) => {
                  setContent(withType(content, type, next))
                  setType(next)
                  setErrors({})
                }}
                itemClassName="px-3.5 text-sm font-medium whitespace-nowrap aria-pressed:font-semibold"
              />
            )}
            <ContentFields
              type={type}
              content={content}
              errors={errors}
              onChange={(next) => {
                setContent(next)
                setErrors({})
              }}
            />
            <SettingsFields value={settings} onChange={setSettings} />
          </DialogBody>
          <DialogFooter>
            <DialogClose asChild>
              <Button type="button" variant="outline" size="m" className="border-input bg-surface">
                Hủy
              </Button>
            </DialogClose>
            <Button type="submit" size="m">
              {checkpoint ? 'Cập nhật mốc' : 'Thêm vào mốc'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

/** The question of a checkpoint, chosen from the course's bank. */
export function PickCheckpointDialog({
  courseId,
  takenIds,
  checkpoint,
  atMs,
  onAttach,
  onClose,
}: DialogProps & {
  courseId: string
  takenIds: string[]
}) {
  const queryClient = useQueryClient()
  const [settings, setSettings] = useState(() => settingsOf(checkpoint))
  return (
    <PickQuestionsDialog
      bank={{ kind: 'course', id: courseId }}
      place="VIDEO"
      takenIds={takenIds}
      title={`${checkpoint ? 'Đổi câu hỏi' : 'Chọn câu từ ngân hàng'} tại ${formatTime(atMs)}`}
      single
      submitText={checkpoint ? 'Đổi câu' : 'Thêm vào mốc'}
      onPick={async ([{ id }]) => {
        // The list has no options, and the preview asks the question before it is saved.
        const { question } = await queryClient.fetchQuery({ ...questionQuery(id), staleTime: 0 })
        const { stem, options, explanation } = question.content
        onAttach({
          ...settings,
          id: checkpoint?.id ?? uuid7(),
          atMs,
          questionId: id,
          question: { type: question.type as AskedType, stem, options, explanation },
          isEdited: false,
          isUsable: true,
          otherUses:
            id === checkpoint?.questionId ? checkpoint.otherUses : question.uses.length,
        })
      }}
      onClose={onClose}
    >
      <SettingsFields value={settings} onChange={setSettings} />
    </PickQuestionsDialog>
  )
}

function Note({ children }: { children: React.ReactNode }) {
  return (
    <Alert variant="warning" role="note" dismissible>
      <CircleAlert />
      <AlertDescription className="text-[13px] leading-5">{children}</AlertDescription>
    </Alert>
  )
}

function SettingsFields({
  value,
  onChange,
}: {
  value: Settings
  onChange: (value: Settings) => void
}) {
  return (
    <div className="grid gap-x-8 gap-y-3 border-t pt-4 sm:grid-cols-2">
      <Toggle
        title="Hiện giải thích"
        description="Sau khi người học trả lời."
        checked={value.showExplanation}
        onChange={(showExplanation) => onChange({ ...value, showExplanation })}
      />
      <Toggle
        title="Cho phép bỏ qua"
        description="Tắt thì phải trả lời mới xem tiếp được."
        checked={value.allowSkip}
        onChange={(allowSkip) => onChange({ ...value, allowSkip })}
      />
    </div>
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
