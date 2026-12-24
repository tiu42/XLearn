import { useId, type ComponentProps, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Controller, useWatch, type Control, type UseFormReturn } from 'react-hook-form'

import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { Switch } from '@/components/ui/switch'
import { Textarea } from '@/components/ui/textarea'
import { FormField } from '@/features/auth/FormField'
import { authoringCoursesQuery } from '@/features/authoring/api'
import { FormCard } from '@/features/authoring/CourseForm'
import { cn } from '@/lib/utils'

import type { ExamValues } from './form'

const GRADING_LABEL = { HIGHEST: 'Lượt cao nhất', LAST: 'Lượt cuối cùng' }

const REVIEW_LABEL = {
  NEVER: 'Không cho xem lại, chỉ hiện điểm',
  IMMEDIATE: 'Ngay khi có điểm',
  AFTER_CLOSE: 'Sau khi kỳ thi đóng',
}

const PUBLISHING = [
  {
    value: false,
    title: 'Công bố thủ công',
    hint: 'Thí sinh chỉ thấy điểm sau khi bạn bấm “Công bố điểm”.',
  },
  {
    value: true,
    title: 'Công bố ngay khi nộp',
    hint: 'Bài có câu tự luận cần chấm thì điểm hiện khi chấm xong.',
  },
]

type TextName =
  | 'title'
  | 'openAt'
  | 'closeAt'
  | 'durationMinutes'
  | 'maxAttempts'
  | 'passScorePct'
  | 'certificateValidityMonths'
  | 'sebQuitUrl'
type FlagName =
  | 'shuffleQuestions'
  | 'shuffleOptions'
  | 'reviewShowCorrectness'
  | 'reviewShowAnswer'
  | 'reviewShowExplanation'
  | 'issuesCertificate'
  | 'requireSeb'

/** Fields only: loading and saving belong to the page (Figma 349:19166). */
export function ExamForm({
  form,
  courseLabel,
  locked = false,
  archived = false,
  readOnly = false,
  cover,
  sebConfig,
  aside,
}: {
  form: UseFormReturn<ExamValues>
  /** None while creating: the course is chosen then, and never changes. */
  courseLabel?: string
  /** Taken by someone: only times, publishing and the review can change (UC-20 3a). */
  locked?: boolean
  archived?: boolean
  /** An invited instructor: the settings are the owner's (22/12/2026). */
  readOnly?: boolean
  /** The cover, above the SEB card. */
  cover: ReactNode
  /** The .seb file, once the exam exists. */
  sebConfig?: ReactNode
  /** Under the SEB card. */
  aside?: ReactNode
}) {
  const uid = useId()
  const { control, register } = form
  const { errors } = form.formState
  const [reviewMode, certificate, requireSeb] = useWatch({
    control,
    name: ['reviewMode', 'issuesCertificate', 'requireSeb'],
  })
  const frozen = archived || readOnly
  const fixed = locked || frozen

  const field = (
    name: TextName,
    label: string,
    hint?: string,
    props: ComponentProps<typeof Input> = {},
  ) => {
    const error = errors[name]?.message
    return (
      <FormField id={`${uid}-${name}`} label={label} error={error} hint={hint}>
        <Input
          id={`${uid}-${name}`}
          aria-invalid={Boolean(error)}
          aria-describedby={`${uid}-${name}-${error ? 'error' : 'hint'}`}
          readOnly={fixed}
          autoComplete="off"
          className={cn((props.readOnly ?? fixed) && 'bg-subtle text-muted-foreground')}
          {...props}
          {...register(name)}
        />
      </FormField>
    )
  }

  return (
    <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_360px]">
      <div className="flex flex-col gap-5">
        <FormCard title="Thông tin chung">
          {field('title', 'Tên kỳ thi', undefined, {
            placeholder: 'Ví dụ: Thi cuối khóa An toàn thông tin',
          })}
          {courseLabel === undefined ? (
            <CourseField id={`${uid}-course`} form={form} />
          ) : (
            <p className="text-sm leading-[21px]">
              <span className="block font-semibold">Khóa học</span>
              <span className="text-text-secondary">{courseLabel}</span>
            </p>
          )}
          <FormField
            id={`${uid}-description`}
            label="Hướng dẫn cho thí sinh"
            error={errors.description?.message}
            hint="Không bắt buộc. Hiện ở trang chi tiết kỳ thi."
          >
            <Textarea
              id={`${uid}-description`}
              rows={4}
              className={cn(fixed && 'bg-subtle text-muted-foreground')}
              readOnly={fixed}
              aria-invalid={Boolean(errors.description)}
              {...register('description')}
            />
          </FormField>
        </FormCard>

        <FormCard title="Thời gian và lượt làm">
          <div className="grid gap-3.5 sm:grid-cols-2">
            {field('openAt', 'Mở lúc', 'Giờ Việt Nam. Để trống: mở bằng tay.', {
              type: 'datetime-local',
              readOnly: frozen,
            })}
            {field('closeAt', 'Đóng lúc', 'Để trống: đóng bằng tay.', {
              type: 'datetime-local',
              readOnly: frozen,
            })}
            {field('durationMinutes', 'Thời lượng (phút)', 'Hết giờ hoặc kỳ thi đóng thì tự nộp.', {
              inputMode: 'numeric',
            })}
            {field('maxAttempts', 'Số lần làm', 'Có thể cấp thêm cho từng người.', {
              inputMode: 'numeric',
            })}
            <FormField id={`${uid}-grading`} label="Cách tính điểm">
              <Controller
                control={control}
                name="gradingMethod"
                render={({ field: { ref, name, value, onChange, onBlur } }) => (
                  <Select
                    id={`${uid}-grading`}
                    ref={ref}
                    name={name}
                    value={value}
                    disabled={fixed}
                    onChange={onChange}
                    onBlur={onBlur}
                  >
                    {Object.entries(GRADING_LABEL).map(([method, label]) => (
                      <option key={method} value={method}>
                        {label}
                      </option>
                    ))}
                  </Select>
                )}
              />
            </FormField>
            {field('passScorePct', 'Điểm đạt (%)', 'Trên tổng điểm của đề.', {
              inputMode: 'decimal',
            })}
          </div>
          <Toggle
            control={control}
            name="shuffleQuestions"
            title="Xáo trộn thứ tự câu hỏi"
            description="Mỗi thí sinh một thứ tự câu khác nhau."
            disabled={fixed}
          />
          <Toggle
            control={control}
            name="shuffleOptions"
            title="Xáo trộn phương án"
            description="Áp dụng cho câu 1 đáp án và nhiều đáp án."
            disabled={fixed}
          />
        </FormCard>

        <FormCard title="Công bố và xem lại">
          <Controller
            control={control}
            name="publishOnSubmit"
            render={({ field: { value, onChange } }) => (
              <fieldset className="flex flex-col gap-3" disabled={frozen}>
                <legend className="mb-2 text-sm leading-[21px] font-semibold">Công bố điểm</legend>
                {PUBLISHING.map((option) => (
                  <label
                    key={option.title}
                    className="flex items-start gap-2.5 text-sm leading-[21px]"
                  >
                    <input
                      type="radio"
                      name={`${uid}-publishing`}
                      className="mt-0.5 size-[18px] shrink-0 accent-primary"
                      checked={value === option.value}
                      onChange={() => onChange(option.value)}
                    />
                    <span>
                      {option.title}
                      <span className="block text-[13px] leading-5 text-muted-foreground">
                        {option.hint}
                      </span>
                    </span>
                  </label>
                ))}
              </fieldset>
            )}
          />
          <FormField
            id={`${uid}-review`}
            label="Thí sinh được xem lại bài"
            hint="Chỉ xem lại được sau khi điểm đã công bố."
          >
            <Controller
              control={control}
              name="reviewMode"
              render={({ field: { ref, name, value, onChange, onBlur } }) => (
                <Select
                  id={`${uid}-review`}
                  ref={ref}
                  name={name}
                  value={value}
                  disabled={frozen}
                  onChange={onChange}
                  onBlur={onBlur}
                >
                  {Object.entries(REVIEW_LABEL).map(([mode, label]) => (
                    <option key={mode} value={mode}>
                      {label}
                    </option>
                  ))}
                </Select>
              )}
            />
          </FormField>
          {reviewMode === 'NEVER' ? null : (
            <fieldset className="flex flex-col gap-3" disabled={frozen}>
              <legend className="mb-2 text-sm leading-[21px] font-semibold">
                Nội dung được xem lại
              </legend>
              <Check
                control={control}
                name="reviewShowCorrectness"
                label="Đúng / sai và điểm từng câu"
              />
              <Check control={control} name="reviewShowAnswer" label="Đáp án đúng" />
              <Check control={control} name="reviewShowExplanation" label="Giải thích" />
            </fieldset>
          )}
        </FormCard>

        <FormCard
          title="Chứng chỉ"
          hint="Cấp tự động cho người đạt khi điểm được công bố."
          action={
            <Flag
              control={control}
              name="issuesCertificate"
              label="Cấp chứng chỉ"
              disabled={fixed}
            />
          }
        >
          {certificate
            ? field('certificateValidityMonths', 'Hiệu lực (tháng)', 'Để trống: không hết hạn.', {
                inputMode: 'numeric',
              })
            : null}
        </FormCard>
      </div>

      <div className="flex flex-col gap-5">
        <FormCard title="Ảnh bìa" hint="Chưa có ảnh riêng thì dùng ảnh của khóa học.">
          {cover}
        </FormCard>
        <FormCard
          title="Safe Exam Browser"
          hint={
            requireSeb
              ? 'Thí sinh chỉ mở được kỳ thi trong SEB với đúng cấu hình.'
              : 'Bật để chỉ cho làm bài trong SEB.'
          }
          action={
            <Flag
              control={control}
              name="requireSeb"
              label="Yêu cầu Safe Exam Browser"
              disabled={fixed}
            />
          }
        >
          {requireSeb ? (
            <>
              {sebConfig ?? (
                <p className="text-[13px] leading-5 text-muted-foreground">
                  Tệp .seb và Config Key được tạo cùng kỳ thi.
                </p>
              )}
              {field(
                'sebQuitUrl',
                'Địa chỉ thoát SEB',
                'Không bắt buộc. SEB tự thoát khi mở địa chỉ này.',
                { placeholder: 'https://…' },
              )}
              <FormField
                id={`${uid}-keys`}
                label="Browser Exam Key"
                error={errors.sebBrowserExamKeys?.message}
                hint="Không bắt buộc, mỗi dòng một khóa. Khớp một khóa ở đây cũng vào thi được, như Config Key."
              >
                <Textarea
                  id={`${uid}-keys`}
                  rows={3}
                  className={cn(
                    'min-h-20 font-mono text-xs md:text-xs',
                    fixed && 'bg-subtle text-muted-foreground',
                  )}
                  spellCheck={false}
                  readOnly={fixed}
                  aria-invalid={Boolean(errors.sebBrowserExamKeys)}
                  {...register('sebBrowserExamKeys')}
                />
              </FormField>
            </>
          ) : null}
        </FormCard>
        {aside}
      </div>
    </div>
  )
}

function CourseField({ id, form }: { id: string; form: UseFormReturn<ExamValues> }) {
  const courses = useQuery(authoringCoursesQuery({ limit: 100 }))
  return (
    <FormField
      id={id}
      label="Khóa học"
      error={courses.isError ? 'Không tải được danh sách khóa học.' : undefined}
      hint="Câu hỏi lấy từ ngân hàng của khóa. Không đổi được sau khi tạo."
    >
      <Select
        // Drawn again once the options are there, or the chosen one would not show.
        key={courses.data ? 'ready' : 'loading'}
        id={id}
        {...form.register('courseId')}
      >
        <option value="">Kỳ thi độc lập, không thuộc khóa nào</option>
        {courses.data?.items
          .filter((course) => course.status !== 'ARCHIVED')
          .map((course) => (
            <option key={course.id} value={course.id}>
              {course.code} · {course.title}
            </option>
          ))}
      </Select>
    </FormField>
  )
}

function Flag({
  control,
  name,
  label,
  disabled,
  id,
  describedBy,
}: {
  control: Control<ExamValues>
  name: FlagName
  /** Unless a label names it by its id. */
  label?: string
  disabled?: boolean
  id?: string
  describedBy?: string
}) {
  return (
    <Controller
      control={control}
      name={name}
      render={({ field: { value, onChange, ref } }) => (
        <Switch
          ref={ref}
          id={id}
          className="mt-0.5"
          aria-label={label}
          aria-describedby={describedBy}
          checked={value}
          disabled={disabled}
          onCheckedChange={onChange}
        />
      )}
    />
  )
}

function Toggle({
  title,
  description,
  ...flag
}: {
  control: Control<ExamValues>
  name: FlagName
  title: string
  description: string
  disabled?: boolean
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
      <Flag {...flag} id={id} describedBy={`${id}-about`} />
    </div>
  )
}

function Check({
  control,
  name,
  label,
}: {
  control: Control<ExamValues>
  name: FlagName
  label: string
}) {
  return (
    <Controller
      control={control}
      name={name}
      render={({ field: { value, onChange } }) => (
        <label className="flex items-center gap-2.5 text-sm leading-[21px]">
          <Checkbox checked={value} onCheckedChange={(checked) => onChange(checked === true)} />
          {label}
        </label>
      )}
    />
  )
}
