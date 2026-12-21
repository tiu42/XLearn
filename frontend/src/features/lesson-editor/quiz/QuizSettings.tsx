import { useId, type ReactNode } from 'react'

import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { Switch } from '@/components/ui/switch'
import { FormField } from '@/features/auth/FormField'
import { GRADING_LABEL } from '@/features/quiz/format'

import { formatPoints, totalPoints, type QuizErrors, type QuizForm } from './draft'

const REVIEW_LABEL = {
  AFTER_SUBMIT: 'Ngay sau khi nộp',
  AFTER_CLOSE: 'Sau khi quiz đóng',
  NEVER: 'Không cho xem, chỉ hiện điểm',
}

/** Tab "Thiết lập" (Figma 337:15156). */
export function QuizSettings({
  quiz,
  errors,
  onChange,
}: {
  quiz: QuizForm
  errors: QuizErrors
  onChange: (quiz: QuizForm) => void
}) {
  const uid = useId()
  const { settings } = quiz
  const set = (change: Partial<QuizForm['settings']>) =>
    onChange({ ...quiz, settings: { ...settings, ...change } })

  const field = (
    name: 'opensAt' | 'closesAt' | 'timeLimitMinutes' | 'maxAttempts' | 'passScore',
    label: string,
    hint: string,
  ) => {
    const isTime = name === 'opensAt' || name === 'closesAt'
    const error = errors[name]
    return (
      <FormField id={`${uid}-${name}`} label={label} error={error} hint={hint}>
        <Input
          id={`${uid}-${name}`}
          type={isTime ? 'datetime-local' : 'text'}
          inputMode={isTime ? undefined : name === 'passScore' ? 'decimal' : 'numeric'}
          value={settings[name]}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? `${uid}-${name}-error` : `${uid}-${name}-hint`}
          onChange={(event) => set({ [name]: event.target.value })}
        />
      </FormField>
    )
  }

  return (
    <div className="flex flex-col gap-5">
      <Group title="Thời gian">
        <div className="grid gap-4 sm:grid-cols-2">
          {field('opensAt', 'Mở từ', 'Giờ Việt Nam. Để trống: mở ngay.')}
          {field('closesAt', 'Đóng lúc', 'Để trống: không đóng.')}
          {field(
            'timeLimitMinutes',
            'Giới hạn thời gian (phút)',
            'Hết giờ tự nộp bài. Để trống: không giới hạn.',
          )}
        </div>
      </Group>
      <Group title="Lượt làm và điểm">
        <div className="grid gap-4 sm:grid-cols-2">
          {field('maxAttempts', 'Số lần làm', 'Để trống: không giới hạn.')}
          <FormField id={`${uid}-grading`} label="Cách tính điểm">
            <Select
              id={`${uid}-grading`}
              value={settings.gradingMethod}
              onChange={(event) =>
                set({ gradingMethod: event.target.value as typeof settings.gradingMethod })
              }
            >
              {Object.entries(GRADING_LABEL).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
          </FormField>
          {field(
            'passScore',
            'Điểm đạt',
            `Trên tổng ${formatPoints(totalPoints(quiz.slots))} điểm. Đạt thì bài hoàn thành.`,
          )}
        </div>
      </Group>
      <Group title="Xáo trộn">
        <Toggle
          title="Xáo trộn thứ tự câu hỏi"
          description="Mỗi lượt có thứ tự câu khác nhau."
          checked={settings.shuffleQuestions}
          onChange={(shuffleQuestions) => set({ shuffleQuestions })}
        />
        <Toggle
          title="Xáo trộn phương án"
          description="Áp dụng cho câu 1 đáp án và nhiều đáp án."
          checked={settings.shuffleOptions}
          onChange={(shuffleOptions) => set({ shuffleOptions })}
        />
      </Group>
      <Group title="Xem lại sau khi nộp">
        <FormField id={`${uid}-review`} label="Thời điểm được xem lại">
          <Select
            id={`${uid}-review`}
            value={settings.reviewPolicy}
            onChange={(event) =>
              set({ reviewPolicy: event.target.value as typeof settings.reviewPolicy })
            }
          >
            {Object.entries(REVIEW_LABEL).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
        </FormField>
        <fieldset
          className="flex flex-col gap-3 disabled:opacity-50"
          disabled={settings.reviewPolicy === 'NEVER'}
        >
          <legend className="mb-2 text-sm leading-[21px] font-semibold">
            Nội dung được xem lại
          </legend>
          {(
            [
              ['reviewShowCorrectness', 'Đúng / sai và điểm từng câu'],
              ['reviewShowAnswer', 'Đáp án đúng'],
              ['reviewShowExplanation', 'Giải thích'],
            ] as const
          ).map(([name, label]) => (
            <label key={name} className="flex items-center gap-2.5 text-sm leading-[21px]">
              <Checkbox
                checked={settings[name]}
                onCheckedChange={(checked) => set({ [name]: checked === true })}
              />
              {label}
            </label>
          ))}
        </fieldset>
      </Group>
    </div>
  )
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section
      aria-label={title}
      className="flex flex-col gap-4 border-t pt-5 first:border-t-0 first:pt-0"
    >
      <h3 className="text-xs font-semibold tracking-wide text-primary-700 uppercase">{title}</h3>
      {children}
    </section>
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
        className="mt-0.5"
        aria-describedby={`${id}-about`}
        checked={checked}
        onCheckedChange={onChange}
      />
    </div>
  )
}
