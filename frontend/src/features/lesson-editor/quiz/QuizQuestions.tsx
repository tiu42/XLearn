import { useId, useState, type FormEvent } from 'react'
import {
  closestCenter,
  DndContext,
  PointerSensor,
  useSensor,
  useSensors,
  type DragEndEvent,
} from '@dnd-kit/core'
import {
  arrayMove,
  SortableContext,
  useSortable,
  verticalListSortingStrategy,
} from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { useQuery } from '@tanstack/react-query'
import { ArrowDown, ArrowUp, CircleAlert, GripVertical, Plus, X } from 'lucide-react'

import { Pill } from '@/components/app/course/Pill'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogBody,
  DialogClose,
  DialogContent,
  DialogFooter,
} from '@/components/ui/dialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { FormField } from '@/features/auth/FormField'
import { topicsQuery, type QuestionRow } from '@/features/question-bank/api'
import { TYPE_LABEL } from '@/features/question-bank/format'
import { NewQuestionDialog } from '@/features/question-bank/NewQuestionDialog'
import { PickQuestionsDialog } from '@/features/question-bank/PickQuestionsDialog'
import { cn } from '@/lib/utils'

import {
  formatPoints,
  newKey,
  toNumber,
  totalPoints,
  type AuthoringQuiz,
  type Slot,
} from './draft'

const MAX_SLOTS = 200

type Adding = 'new' | 'bank' | 'random'

/** Why a quiz cannot ask it, or null. */
const whyNot = ({ type, usage }: QuestionRow) =>
  type === 'SHORT_TEXT' ? 'Tự luận chỉ dùng cho kỳ thi' : usage === 'EXAM' ? 'Chỉ dùng cho kỳ thi' : null

const fixedSlot = (id: string, type: QuestionRow['type'], stem: string): Slot => ({
  key: newKey(),
  questionId: id,
  topicId: null,
  points: '1',
  question: { type, stem },
  topicName: null,
  isUsable: true,
})

/** Tab "Câu hỏi" (Figma 337:15514, locked 337:15865). */
export function QuizQuestions({
  courseId,
  saved,
  slots,
  error,
  onChange,
}: {
  courseId: string
  /** As last saved: the attempts, and the topics short of questions. */
  saved: AuthoringQuiz
  slots: Slot[]
  error: string | undefined
  onChange: (slots: Slot[]) => void
}) {
  const [adding, setAdding] = useState<Adding | null>(null)
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 4 } }))
  const locked = saved.attemptCount > 0
  const close = () => setAdding(null)

  function add(more: Slot[]) {
    onChange([...slots, ...more].slice(0, MAX_SLOTS))
    close()
  }

  function onDragEnd({ active, over }: DragEndEvent) {
    const from = slots.findIndex((s) => s.key === active.id)
    const to = slots.findIndex((s) => s.key === over?.id)
    if (from >= 0 && to >= 0 && from !== to) onChange(arrayMove(slots, from, to))
  }

  return (
    <div className="flex flex-col gap-4">
      {locked ? (
        <Alert variant="warning" role="note">
          <CircleAlert />
          <AlertDescription className="text-[13px] leading-5">
            Quiz đã có {saved.attemptCount} lượt làm của {saved.attemptUserCount} người: không thêm,
            bớt, đổi thứ tự hay đổi điểm câu được nữa. Thiết lập vẫn sửa được.
          </AlertDescription>
        </Alert>
      ) : null}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm font-semibold">
          {slots.length} câu · {formatPoints(totalPoints(slots))} điểm
        </p>
        {locked ? null : (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button type="button" size="s" disabled={slots.length >= MAX_SLOTS}>
                <Plus aria-hidden />
                Thêm câu
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-72">
              {(
                [
                  ['new', 'Câu mới', 'Soạn câu và lưu vào ngân hàng của khóa'],
                  ['bank', 'Từ ngân hàng', 'Chọn câu Đã duyệt'],
                  ['random', 'Câu ngẫu nhiên', 'Bốc N câu từ một topic mỗi lượt'],
                ] as const
              ).map(([value, title, description]) => (
                <DropdownMenuItem
                  key={value}
                  className="flex-col items-start gap-0 px-3 py-2"
                  onSelect={() => setAdding(value)}
                >
                  <span className="text-sm font-semibold">{title}</span>
                  <span className="text-[13px] text-muted-foreground">{description}</span>
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>
        )}
      </div>
      {error ? (
        <p role="alert" className="text-[13px] leading-5 text-destructive">
          {error}
        </p>
      ) : null}
      {slots.length === 0 ? (
        <p className="rounded-xl border border-dashed px-6 py-12 text-center text-sm text-muted-foreground">
          Quiz chưa có câu hỏi. Quiz cần ít nhất một câu mới xuất bản được.
        </p>
      ) : (
        <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={onDragEnd}>
          <SortableContext items={slots.map((s) => s.key)} strategy={verticalListSortingStrategy}>
            <ol className="divide-y overflow-hidden rounded-xl border">
              {slots.map((slot, index) => (
                <SlotRow
                  key={slot.key}
                  slot={slot}
                  index={index}
                  locked={locked}
                  onUp={index > 0 ? () => onChange(arrayMove(slots, index, index - 1)) : undefined}
                  onDown={
                    index < slots.length - 1
                      ? () => onChange(arrayMove(slots, index, index + 1))
                      : undefined
                  }
                  onPoints={(points) =>
                    onChange(slots.map((s) => (s.key === slot.key ? { ...s, points } : s)))
                  }
                  onRemove={() => onChange(slots.filter((s) => s.key !== slot.key))}
                />
              ))}
            </ol>
          </SortableContext>
        </DndContext>
      )}
      {saved.shortTopics.map((topic) => (
        <Alert key={topic.topicId} variant="warning" role="note">
          <CircleAlert />
          <AlertDescription className="text-[13px] leading-5">
            Topic “{topic.topicName}” chỉ còn {topic.available} câu Đã duyệt để bốc, bản đã lưu cần{' '}
            {topic.needed}. Quiz không xuất bản được cho đến khi đủ câu.
          </AlertDescription>
        </Alert>
      ))}
      {adding === 'bank' ? (
        <PickQuestionsDialog
          bank={{ kind: 'course', id: courseId }}
          takenIds={new Set(slots.flatMap((s) => s.questionId ?? []))}
          whyNot={whyNot}
          onPick={(rows) => add(rows.map((row) => fixedSlot(row.id, row.type, row.stem)))}
          onClose={close}
        />
      ) : adding === 'new' ? (
        <NewQuestionDialog
          bank={{ kind: 'course', id: courseId }}
          types={['SINGLE', 'MULTI', 'TRUE_FALSE', 'FILL']}
          usage="PRACTICE"
          onCreated={(question) => add([fixedSlot(question.id, question.type, question.stem)])}
          onClose={close}
        />
      ) : adding === 'random' ? (
        <RandomDialog courseId={courseId} onAdd={add} onClose={close} />
      ) : null}
    </div>
  )
}

function SlotRow({
  slot,
  index,
  locked,
  onUp,
  onDown,
  onPoints,
  onRemove,
}: {
  slot: Slot
  index: number
  locked: boolean
  onUp?: () => void
  onDown?: () => void
  onPoints: (points: string) => void
  onRemove: () => void
}) {
  const { listeners, setNodeRef, setActivatorNodeRef, transform, transition, isDragging } =
    useSortable({ id: slot.key, disabled: locked })
  const points = toNumber(slot.points)
  const n = index + 1
  return (
    <li
      ref={setNodeRef}
      style={{ transform: CSS.Translate.toString(transform), transition }}
      className={cn(
        'flex items-center gap-3 bg-card px-4 py-3',
        isDragging && 'relative z-10 shadow-lg',
      )}
    >
      {locked ? null : (
        // For the mouse and touch only: the buttons do the same from the keyboard.
        <span
          ref={setActivatorNodeRef}
          {...listeners}
          aria-hidden
          title="Kéo để sắp xếp"
          className="-m-2 flex shrink-0 cursor-grab touch-none p-2 text-muted-foreground active:cursor-grabbing"
        >
          <GripVertical className="size-4" />
        </span>
      )}
      <span className="w-6 shrink-0 text-sm font-semibold text-muted-foreground">{n}</span>
      <div className="min-w-0 flex-1">
        <p className="line-clamp-3 text-sm leading-[21px] wrap-anywhere">
          {slot.topicId
            ? `Câu ngẫu nhiên từ topic “${slot.topicName ?? 'đã xóa'}”`
            : (slot.question?.stem ?? 'Câu hỏi không còn')}
        </p>
        <p className="mt-1 flex flex-wrap gap-2">
          <Pill tone={slot.topicId ? 'warning' : 'neutral'}>
            {slot.question ? TYPE_LABEL[slot.question.type] : 'Ngẫu nhiên'}
          </Pill>
          {slot.isUsable ? null : <Pill tone="brand">Đã ngưng dùng</Pill>}
        </p>
      </div>
      {locked ? (
        <span className="text-sm font-semibold whitespace-nowrap">
          {formatPoints(points || 0)} đ
        </span>
      ) : (
        <>
          <Input
            className="h-9 w-20 text-right"
            inputMode="decimal"
            aria-label={`Điểm câu ${n}`}
            aria-invalid={!(points > 0 && points <= 1000)}
            value={slot.points}
            onChange={(event) => onPoints(event.target.value)}
          />
          <div className="flex shrink-0">
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={`Chuyển câu ${n} lên`}
              disabled={!onUp}
              onClick={onUp}
            >
              <ArrowUp aria-hidden />
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={`Chuyển câu ${n} xuống`}
              disabled={!onDown}
              onClick={onDown}
            >
              <ArrowDown aria-hidden />
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={`Bỏ câu ${n}`}
              onClick={onRemove}
            >
              <X aria-hidden />
            </Button>
          </div>
        </>
      )}
    </li>
  )
}

/** Figma 337:16632, by topic only. */
function RandomDialog({
  courseId,
  onAdd,
  onClose,
}: {
  courseId: string
  onAdd: (slots: Slot[]) => void
  onClose: () => void
}) {
  const uid = useId()
  const topics = useQuery(topicsQuery({ kind: 'course', id: courseId }))
  const [topicId, setTopicId] = useState('')
  const [count, setCount] = useState('1')
  const [points, setPoints] = useState('1')
  const [checked, setChecked] = useState(false)
  const topic = topics.data?.find((t) => t.id === topicId)
  const badCount = !/^\d+$/.test(count) || Number(count) < 1 || Number(count) > 100
  const value = toNumber(points)
  const badPoints = !(value > 0 && value <= 1000)

  function submit(event: FormEvent) {
    event.preventDefault()
    event.stopPropagation() // not the form of the page
    setChecked(true)
    if (!topic || badCount || badPoints) return
    onAdd(
      Array.from({ length: Number(count) }, () => ({
        key: newKey(),
        questionId: null,
        topicId: topic.id,
        points,
        question: null,
        topicName: topic.name,
        isUsable: true,
      })),
    )
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent title="Thêm câu ngẫu nhiên" className="w-[520px]">
        <form noValidate onSubmit={submit}>
          <DialogBody>
            <p className="text-[13px] leading-5 text-muted-foreground">
              Mỗi lượt làm, hệ thống bốc ngẫu nhiên số câu dưới đây từ các câu Đã duyệt của topic.
              Người học khác nhau có thể nhận câu khác nhau.
            </p>
            <FormField
              id={`${uid}-topic`}
              label="Topic"
              error={checked && !topic ? 'Chọn topic.' : undefined}
              hint={
                topics.data?.length === 0
                  ? 'Khóa chưa có topic. Thêm ở trang Ngân hàng câu hỏi.'
                  : topic
                    ? `Topic có ${topic.approvedCount} câu Đã duyệt. Câu cố định trong quiz, câu tự luận và câu chỉ dành cho kỳ thi không được bốc.`
                    : undefined
              }
            >
              <Select
                id={`${uid}-topic`}
                value={topicId}
                aria-invalid={checked && !topic}
                onChange={(event) => setTopicId(event.target.value)}
              >
                <option value="">Chọn topic</option>
                {topics.data?.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
              </Select>
            </FormField>
            <div className="grid gap-4 sm:grid-cols-2">
              <FormField
                id={`${uid}-count`}
                label="Số câu"
                error={checked && badCount ? 'Nhập số câu, từ 1 đến 100.' : undefined}
              >
                <Input
                  id={`${uid}-count`}
                  inputMode="numeric"
                  value={count}
                  aria-invalid={checked && badCount}
                  onChange={(event) => setCount(event.target.value.trim())}
                />
              </FormField>
              <FormField
                id={`${uid}-points`}
                label="Điểm mỗi câu"
                error={checked && badPoints ? 'Nhập số điểm lớn hơn 0.' : undefined}
              >
                <Input
                  id={`${uid}-points`}
                  inputMode="decimal"
                  value={points}
                  aria-invalid={checked && badPoints}
                  onChange={(event) => setPoints(event.target.value)}
                />
              </FormField>
            </div>
          </DialogBody>
          <DialogFooter>
            <DialogClose asChild>
              <Button type="button" variant="outline" size="m" className="border-input bg-surface">
                Hủy
              </Button>
            </DialogClose>
            <Button type="submit" size="m">
              Thêm {badCount ? '' : count} câu ngẫu nhiên
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
