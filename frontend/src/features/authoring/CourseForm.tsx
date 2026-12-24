import { useId, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Controller, useWatch, type UseFormReturn } from 'react-hook-form'

import { formatDuration, LEVEL_LABEL } from '@/components/app/course/format'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { Switch } from '@/components/ui/switch'
import { Textarea } from '@/components/ui/textarea'
import { FormField } from '@/features/auth/FormField'
import { categoriesQuery } from '@/features/catalog/api'
import { cn } from '@/lib/utils'

import type { AuthoringCourse } from './api'
import { DepartmentPicker } from './DepartmentPicker'
import type { CourseValues } from './form'
import { categoryOptions } from './format'

const RULES = [
  {
    value: 'ALL_LESSONS',
    label: 'Hoàn thành mọi bài bắt buộc',
    hint: 'Học xong tất cả bài học và đạt các quiz bắt buộc.',
  },
  {
    value: 'PASS_EXAM',
    label: 'Đạt kỳ thi cuối khóa',
    hint: 'Chỉ cần thi đạt, không bắt buộc học hết bài.',
  },
  {
    value: 'ALL_LESSONS_AND_EXAM',
    label: 'Cả hai',
    hint: 'Học xong các bài bắt buộc và thi đạt kỳ thi cuối khóa.',
  },
] as const

const VALIDITY_MONTHS = [6, 12, 24, 36]

export function FormCard({
  title,
  hint,
  action,
  className,
  children,
}: {
  title: string
  hint?: string
  className?: string
  /** On the right of the title, e.g. a switch. */
  action?: ReactNode
  children?: ReactNode
}) {
  return (
    <section className={cn('flex flex-col gap-3.5 rounded-2xl border bg-card p-5', className)}>
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-base leading-6 font-semibold">{title}</h2>
          {hint ? <p className="text-[13px] leading-5 text-muted-foreground">{hint}</p> : null}
        </div>
        {action}
      </div>
      {children}
    </section>
  )
}

/** Attributes tying an input to the message FormField shows under it. */
function described(id: string, error: unknown) {
  return {
    id,
    'aria-invalid': Boolean(error),
    'aria-describedby': error ? `${id}-error` : `${id}-hint`,
  }
}

/** Figma 346:18949. Fields only: loading, saving and the cover belong to the page. */
export function CourseForm({
  form,
  course,
  cover,
  attachments,
  onChangeInstructors,
  ownerFields = true,
  locked = false,
}: {
  form: UseFormReturn<CourseValues>
  /** The course being edited; none while creating one. */
  course?: AuthoringCourse
  cover: ReactNode
  /** Saved by itself (the files of the course); absent before the course exists. */
  attachments?: ReactNode
  /** Left out when the user may not (only the owner and admins). */
  onChangeInstructors?: () => void
  /** False for an invited instructor: self-enrolment and certificates are read-only. */
  ownerFields?: boolean
  /** While a request to publish waits: only what needs no publishing changes. */
  locked?: boolean
}) {
  const uid = useId()
  const { control, register } = form
  const { errors } = form.formState
  const [minutes, rule, selfEnroll, scope, certificate, months, shortText] = useWatch({
    control,
    name: [
      'estimatedMinutes',
      'completionRule',
      'selfEnrollEnabled',
      'selfEnrollScope',
      'issuesCertificate',
      'certificateValidityMonths',
      'shortDescription',
    ],
  })
  const categories = useQuery(categoriesQuery)
  const exams = course?.exams ?? []
  const id = (name: string) => `${uid}-${name}`
  const validity = [
    ...new Set([...VALIDITY_MONTHS, ...(months ? [Number(months)] : [])]),
  ].sort((a, b) => a - b)

  return (
    <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_360px]">
      <div className="flex flex-col gap-5">
        <FormCard
          title="Thông tin cơ bản"
          hint="Hiển thị cho người học trong Danh mục khóa học."
        >
          <fieldset disabled={locked} className="contents">
            <FormField id={id('title')} label="Tên khóa học" error={errors.title?.message}>
              <Input
                {...described(id('title'), errors.title)}
                placeholder="Ví dụ: An toàn thông tin cho nhân viên"
                {...register('title')}
              />
            </FormField>
            <div className="grid gap-3.5 sm:grid-cols-2">
              <FormField
                id={id('category')}
                label="Danh mục"
                error={
                  errors.categoryId?.message ??
                  (categories.isError ? 'Không tải được danh mục.' : undefined)
                }
              >
                <Select
                  // Drawn again once the options are there, or the chosen one would not show.
                  key={categories.data ? 'ready' : 'loading'}
                  {...described(id('category'), errors.categoryId)}
                  {...register('categoryId')}
                >
                  <option value="">Chọn danh mục</option>
                  {categoryOptions(categories.data ?? []).map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </Select>
              </FormField>
              <FormField id={id('level')} label="Cấp độ">
                <Select id={id('level')} {...register('level')}>
                  {Object.entries(LEVEL_LABEL).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </Select>
              </FormField>
              <FormField
                id={id('code')}
                label="Mã khóa"
                error={errors.code?.message}
                hint={
                  course
                    ? 'Hiển thị trên kỳ thi của khóa.'
                    : 'Hiển thị trên kỳ thi của khóa. Bỏ trống để hệ thống tự tạo.'
                }
              >
                <Input
                  {...described(id('code'), errors.code)}
                  placeholder="Ví dụ: ATTT-101"
                  autoComplete="off"
                  maxLength={20}
                  className="uppercase placeholder:normal-case"
                  {...register('code')}
                />
              </FormField>
              <FormField
                id={id('minutes')}
                label="Thời lượng dự kiến (phút)"
                error={errors.estimatedMinutes?.message}
                hint={
                  /^[1-9]\d*$/.test(minutes) && Number(minutes) >= 60
                    ? `Khoảng ${formatDuration(Number(minutes))}.`
                    : 'Không bắt buộc.'
                }
              >
                <Input
                  {...described(id('minutes'), errors.estimatedMinutes)}
                  inputMode="numeric"
                  placeholder="Ví dụ: 90"
                  {...register('estimatedMinutes')}
                />
              </FormField>
            </div>
            <FormField
              id={id('short')}
              label="Mô tả ngắn"
              error={errors.shortDescription?.message}
              hint={`Một, hai câu dưới tên khóa. ${shortText.length}/300 ký tự.`}
            >
              <Textarea
                {...described(id('short'), errors.shortDescription)}
                className="min-h-20"
                {...register('shortDescription')}
              />
            </FormField>
            <FormField
              id={id('description')}
              label="Mô tả chi tiết"
              error={errors.description?.message}
              hint="Hiển thị ở trang chi tiết khóa học."
            >
              <Textarea
                {...described(id('description'), errors.description)}
                className="min-h-40"
                {...register('description')}
              />
            </FormField>
          </fieldset>
          {course && course.instructors.length > 0 ? (
            <div className="flex flex-wrap items-start justify-between gap-3 text-sm leading-[21px]">
              <div className="min-w-0">
                <p className="font-semibold">Giảng viên phụ trách</p>
                <ul className="mt-1 text-text-secondary">
                  {course.instructors.map((i) => (
                    <li key={i.id}>
                      {i.fullName}
                      {i.isOwner ? ' (phụ trách chính)' : ''}
                    </li>
                  ))}
                </ul>
              </div>
              {onChangeInstructors ? (
                <Button
                  type="button"
                  variant="outline"
                  size="s"
                  className="border-input bg-surface"
                  onClick={onChangeInstructors}
                >
                  Thay đổi
                </Button>
              ) : null}
            </div>
          ) : null}
        </FormCard>

        <fieldset disabled={locked} className="contents">
          <FormCard
            title="Điều kiện hoàn thành"
            hint="Khóa được tính hoàn thành cho người học khi đạt điều kiện này."
          >
            <fieldset className="flex flex-col gap-2.5">
              <legend className="sr-only">Điều kiện hoàn thành</legend>
              {RULES.map((option) => {
                // Without an exam of its own the course can only be completed by its lessons.
                const disabled =
                  option.value !== 'ALL_LESSONS' && option.value !== rule && exams.length === 0
                return (
                  <label
                    key={option.value}
                    className={cn(
                      'flex items-start gap-3 rounded-xl border p-3.5 has-focus-visible:ring-3 has-focus-visible:ring-ring/50',
                      rule === option.value && 'border-brand-border bg-brand-subtle',
                      disabled ? 'opacity-60' : 'cursor-pointer',
                    )}
                  >
                    <input
                      type="radio"
                      value={option.value}
                      className="mt-0.5 size-4 shrink-0 accent-primary outline-none"
                      {...register('completionRule')}
                      disabled={disabled}
                    />
                    <span>
                      <span className="block text-sm leading-[21px] font-semibold">
                        {option.label}
                      </span>
                      <span className="block text-[13px] leading-5 text-muted-foreground">
                        {option.hint}
                      </span>
                    </span>
                  </label>
                )
              })}
            </fieldset>
            {rule !== 'ALL_LESSONS' ? (
              <FormField
                id={id('exam')}
                label="Kỳ thi cuối khóa"
                error={errors.finalExamId?.message}
              >
                <Select
                  {...described(id('exam'), errors.finalExamId)}
                  {...register('finalExamId')}
                >
                  <option value="">Chọn kỳ thi</option>
                  {exams.map((exam) => (
                    <option key={exam.id} value={exam.id}>
                      {exam.title}
                      {exam.status === 'DRAFT' ? ' (bản nháp)' : ''}
                    </option>
                  ))}
                </Select>
              </FormField>
            ) : exams.length === 0 ? (
              <p className="text-[13px] leading-5 text-muted-foreground">
                Khóa chưa có kỳ thi nào nên chưa chọn được điều kiện theo kỳ thi.
              </p>
            ) : null}
          </FormCard>
          {attachments ? (
            <div className="rounded-2xl border bg-card p-6">{attachments}</div>
          ) : null}
        </fieldset>
      </div>

      <div className="flex flex-col gap-5">
        <FormCard title="Ảnh bìa" hint="Tỉ lệ 16:9, tối thiểu 1280×720, tối đa 5 MB.">
          <fieldset disabled={locked} className="contents">
            {cover}
          </fieldset>
        </FormCard>

        {/* Who may join and what they get: the owner's (22/12/2026). */}
        <fieldset disabled={!ownerFields} className="contents">
          {ownerFields && course?.status !== 'PUBLISHED' ? null : (
            <p className="text-[13px] leading-5 text-muted-foreground">
              {ownerFields
                ? 'Tự đăng ký và chứng chỉ có hiệu lực ngay khi lưu, không chờ xuất bản lại.'
                : 'Tự đăng ký và chứng chỉ do quản lý đào tạo phụ trách khóa thiết lập.'}
            </p>
          )}
          <FormCard
            title="Cho phép tự đăng ký"
            hint="Khóa hiện trong Danh mục khóa học và người học tự tham gia được."
            action={
              <Controller
                control={control}
                name="selfEnrollEnabled"
                render={({ field }) => (
                  <Switch
                    ref={field.ref}
                    aria-label="Cho phép tự đăng ký"
                    className="mt-0.5"
                    checked={field.value}
                    onBlur={field.onBlur}
                    onCheckedChange={field.onChange}
                  />
                )}
              />
            }
          >
            {selfEnroll ? (
              <>
                <FormField id={id('scope')} label="Đối tượng được tự đăng ký">
                  <Select id={id('scope')} {...register('selfEnrollScope')}>
                    <option value="COMPANY">Toàn công ty</option>
                    <option value="DEPARTMENTS">Chỉ các phòng ban được chọn</option>
                  </Select>
                </FormField>
                {scope === 'DEPARTMENTS' ? (
                  <Controller
                    control={control}
                    name="departmentIds"
                    render={({ field }) => (
                      <div className="flex flex-col gap-1.5">
                        <DepartmentPicker
                          ref={field.ref}
                          label="Phòng ban được tự đăng ký"
                          value={field.value}
                          onChange={field.onChange}
                          invalid={Boolean(errors.departmentIds)}
                          describedBy={id('departments')}
                        />
                        <p
                          id={id('departments')}
                          className={cn(
                            'text-[13px] leading-5 text-muted-foreground',
                            errors.departmentIds && 'text-destructive',
                          )}
                        >
                          {errors.departmentIds?.message ??
                            'Chọn một phòng ban là gồm cả các phòng ban trực thuộc.'}
                        </p>
                      </div>
                    )}
                  />
                ) : null}
              </>
            ) : null}
          </FormCard>

          <FormCard
            title="Cấp chứng chỉ khi hoàn thành"
            hint="Thay đổi chỉ áp dụng cho chứng chỉ cấp sau này."
            action={
              <Controller
                control={control}
                name="issuesCertificate"
                render={({ field }) => (
                  <Switch
                    ref={field.ref}
                    aria-label="Cấp chứng chỉ khi hoàn thành"
                    className="mt-0.5"
                    checked={field.value}
                    onBlur={field.onBlur}
                    onCheckedChange={field.onChange}
                  />
                )}
              />
            }
          >
            {certificate ? (
              <FormField id={id('validity')} label="Thời hạn chứng chỉ">
                <Select id={id('validity')} {...register('certificateValidityMonths')}>
                  <option value="">Vô thời hạn</option>
                  {validity.map((n) => (
                    <option key={n} value={n}>
                      {n} tháng
                    </option>
                  ))}
                </Select>
              </FormField>
            ) : null}
          </FormCard>
        </fieldset>
      </div>
    </div>
  )
}
