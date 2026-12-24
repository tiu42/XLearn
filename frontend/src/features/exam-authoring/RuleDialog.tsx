import { useId, useState, type FormEvent } from 'react'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogBody,
  DialogClose,
  DialogContent,
  DialogFooter,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { FormField } from '@/features/auth/FormField'
import { DIFFICULTY_LABEL } from '@/features/question-bank/format'

import { toNumber } from './form'
import { availableFor, MAX_QUESTIONS, newRule, type RuleDraft } from './paper'

/** "Thêm quy tắc": like adding random questions to a quiz, with the difficulty exams also have. */
export function RuleDialog({
  sources,
  rules,
  onAdd,
  onClose,
}: {
  sources: Parameters<typeof availableFor>[1]
  /** Those of the paper: one per topic and difficulty. */
  rules: RuleDraft[]
  onAdd: (rule: RuleDraft) => void
  onClose: () => void
}) {
  const uid = useId()
  const [rule, setRule] = useState(newRule)
  const [checked, setChecked] = useState(false)
  const change = (patch: Partial<RuleDraft>) => setRule({ ...rule, ...patch })

  const topic = sources.find((source) => source.id === rule.topicId)
  const available = availableFor(rule, sources)
  const taken = rules.some(
    (other) => other.topicId === rule.topicId && other.difficulty === rule.difficulty,
  )
  const count = /^\d+$/.test(rule.count) ? Number(rule.count) : 0
  const points = toNumber(rule.points)
  const topicError = !topic
    ? 'Chọn topic.'
    : taken
      ? 'Đã có quy tắc cho topic và độ khó này. Sửa số câu ở quy tắc đó.'
      : undefined
  const countError =
    count < 1 || count > MAX_QUESTIONS ? `Nhập số câu, từ 1 đến ${MAX_QUESTIONS}.` : undefined
  const pointsError = !(points >= 0 && points <= 1000) ? 'Nhập điểm từ 0 đến 1.000.' : undefined

  function submit(event: FormEvent) {
    event.preventDefault()
    event.stopPropagation() // not the form of the page
    setChecked(true)
    if (!topic || topicError || countError || pointsError) return
    onAdd({ ...rule, topicName: topic.name })
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent title="Thêm quy tắc bốc câu" className="w-[520px]">
        <form noValidate onSubmit={submit}>
          <DialogBody>
            <p className="text-[13px] leading-5 text-muted-foreground">
              Mỗi lượt làm, hệ thống bốc ngẫu nhiên số câu dưới đây từ các câu Đã duyệt của topic.
              Thí sinh khác nhau có thể nhận câu khác nhau.
            </p>
            <FormField
              id={`${uid}-topic`}
              label="Topic"
              error={checked ? topicError : undefined}
              hint={available === null ? undefined : `Có ${available} câu để bốc.`}
            >
              <Select
                id={`${uid}-topic`}
                value={rule.topicId}
                aria-invalid={checked && Boolean(topicError)}
                onChange={(event) => change({ topicId: event.target.value })}
              >
                <option value="">Chọn topic</option>
                {sources.map((source) => (
                  <option key={source.id} value={source.id}>
                    {source.name}
                  </option>
                ))}
              </Select>
            </FormField>
            <FormField id={`${uid}-difficulty`} label="Độ khó">
              <Select
                id={`${uid}-difficulty`}
                value={rule.difficulty}
                onChange={(event) =>
                  change({ difficulty: event.target.value as RuleDraft['difficulty'] })
                }
              >
                <option value="">Bất kỳ</option>
                {Object.entries(DIFFICULTY_LABEL).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </Select>
            </FormField>
            <div className="grid gap-4 sm:grid-cols-2">
              <FormField
                id={`${uid}-count`}
                label="Số câu"
                error={checked ? countError : undefined}
              >
                <Input
                  id={`${uid}-count`}
                  inputMode="numeric"
                  value={rule.count}
                  aria-invalid={checked && Boolean(countError)}
                  onChange={(event) => change({ count: event.target.value.trim() })}
                />
              </FormField>
              <FormField
                id={`${uid}-points`}
                label="Điểm mỗi câu"
                error={checked ? pointsError : undefined}
              >
                <Input
                  id={`${uid}-points`}
                  inputMode="decimal"
                  value={rule.points}
                  aria-invalid={checked && Boolean(pointsError)}
                  onChange={(event) => change({ points: event.target.value })}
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
              Thêm quy tắc
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
