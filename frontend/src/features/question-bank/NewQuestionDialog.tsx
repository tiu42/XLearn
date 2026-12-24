import { useId, useState, type FormEvent } from 'react'
import { useQuery } from '@tanstack/react-query'

import { SegmentedControl } from '@/components/app/SegmentedControl'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogBody,
  DialogClose,
  DialogContent,
  DialogFooter,
} from '@/components/ui/dialog'
import { Select } from '@/components/ui/select'
import { FormField } from '@/features/auth/FormField'
import { errorMessage } from '@/lib/problem'

import {
  topicsQuery,
  useCreateQuestion,
  type Bank,
  type Difficulty,
  type QuestionContent,
  type QuestionDetail,
  type QuestionType,
  type Usage,
} from './api'
import { BLANK, check, trimmed, withType, type ContentErrors } from './content'
import { ContentFields } from './ContentFields'
import { DIFFICULTY_LABEL, optionsOf, TYPE_LABEL } from './format'

/** A question written where it is needed: it goes to the bank, approved, then to the caller. */
export function NewQuestionDialog({
  bank,
  types,
  usage,
  onCreated,
  onClose,
}: {
  bank: Bank
  types: QuestionType[]
  usage: Usage
  onCreated: (question: QuestionDetail) => void
  onClose: () => void
}) {
  const uid = useId()
  const topics = useQuery(topicsQuery(bank))
  const create = useCreateQuestion(bank)
  const [type, setType] = useState<QuestionType>('SINGLE')
  const [content, setContent] = useState<QuestionContent>(BLANK)
  const [difficulty, setDifficulty] = useState<Difficulty>('MEDIUM')
  const [topicId, setTopicId] = useState('')
  const [errors, setErrors] = useState<ContentErrors>({})

  function submit(event: FormEvent) {
    event.preventDefault()
    event.stopPropagation() // React would send the form of the page under the dialog too
    if (create.isPending) return
    const sent = trimmed(content)
    const found = check(type, sent)
    setErrors(found)
    if (Object.keys(found).length) return
    create.mutate(
      {
        type,
        usage,
        difficulty,
        topicIds: topicId ? [topicId] : [],
        content: sent,
        approve: true,
      },
      { onSuccess: onCreated },
    )
  }

  return (
    <Dialog open onOpenChange={(open) => !open && !create.isPending && onClose()}>
      <DialogContent title="Câu hỏi mới" className="w-[720px]">
        <form noValidate className="flex min-h-0 flex-col" onSubmit={submit}>
          <DialogBody>
            <p className="text-[13px] leading-5 text-muted-foreground">
              Câu được lưu vào ngân hàng câu hỏi, trạng thái Đã duyệt.
            </p>
            <SegmentedControl<QuestionType>
              label="Loại câu"
              options={optionsOf(TYPE_LABEL)
                .filter((o) => types.includes(o.value))
                .map((o) => ({ ...o, content: o.label }))}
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
            <div className="grid gap-4 sm:grid-cols-2">
              <FormField id={`${uid}-topic`} label="Topic">
                <Select
                  id={`${uid}-topic`}
                  value={topicId}
                  onChange={(event) => setTopicId(event.target.value)}
                >
                  <option value="">Không gắn topic</option>
                  {topics.data?.map((topic) => (
                    <option key={topic.id} value={topic.id}>
                      {topic.name}
                    </option>
                  ))}
                </Select>
              </FormField>
              <FormField id={`${uid}-difficulty`} label="Độ khó">
                <Select
                  id={`${uid}-difficulty`}
                  value={difficulty}
                  onChange={(event) => setDifficulty(event.target.value as Difficulty)}
                >
                  {optionsOf(DIFFICULTY_LABEL).map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </Select>
              </FormField>
            </div>
            {create.error ? (
              <p role="alert" className="text-[13px] leading-5 text-destructive">
                {errorMessage(create.error)}
              </p>
            ) : null}
          </DialogBody>
          <DialogFooter>
            <DialogClose asChild>
              <Button
                type="button"
                variant="outline"
                size="m"
                className="border-input bg-surface"
                disabled={create.isPending}
              >
                Hủy
              </Button>
            </DialogClose>
            <Button type="submit" size="m" disabled={create.isPending}>
              {create.isPending ? 'Đang lưu…' : 'Lưu và thêm'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
