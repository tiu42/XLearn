import { useId } from 'react'
import { Controller, useWatch, type UseFormReturn } from 'react-hook-form'

import { formatDay, vnDay } from '@/components/app/course/format'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { Switch } from '@/components/ui/switch'
import { FormField } from '@/features/auth/FormField'
import type { Outline } from '@/features/authoring/outline/api'
import { lessonNumbers } from '@/features/authoring/outline/format'

import type { AuthoringLesson } from './api'
import type { LessonValues } from './form'
import { videoMinutes } from './video/minutes'

/** "Cài đặt bài học" (Figma 318:19455), without the attachments, which come later. */
export function LessonSettings({
  form,
  lesson,
  outline,
  hidden,
}: {
  form: UseFormReturn<LessonValues>
  lesson: AuthoringLesson
  outline: Outline
  /** A question is being written in its place. */
  hidden: boolean
}) {
  const uid = useId()
  const { errors } = form.formState
  const isVideo = lesson.type === 'VIDEO'
  const typedMinutes = useWatch({ control: form.control, name: 'estimatedMinutes' })
  const minutes = videoMinutes(lesson.video)
  const numbers = lessonNumbers(outline)
  const lessons = outline.modules.flatMap((m) => m.lessons)
  const at = lessons.findIndex((l) => l.id === lesson.id)
  // Only lessons before this one; the one set already is kept in the list whatever its place.
  const choices = lessons.filter(
    (l, i) => l.id !== lesson.id && (i < at || l.id === lesson.prerequisiteLessonId),
  )

  return (
    <aside
      aria-label="Cài đặt bài học"
      hidden={hidden}
      className="[&[hidden]]:hidden flex flex-col gap-4 rounded-2xl border bg-card p-5"
    >
      <h2 className="text-base leading-6 font-semibold">Cài đặt bài học</h2>
      <FormField
        id={`${uid}-minutes`}
        label="Thời lượng ước tính (phút)"
        error={errors.estimatedMinutes?.message}
      >
        <Input
          id={`${uid}-minutes`}
          inputMode="numeric"
          placeholder="Chưa đặt"
          aria-invalid={Boolean(errors.estimatedMinutes)}
          aria-describedby={errors.estimatedMinutes ? `${uid}-minutes-error` : undefined}
          {...form.register('estimatedMinutes')}
        />
      </FormField>
      {minutes && typedMinutes.trim() !== String(minutes) ? (
        <button
          type="button"
          className="-mt-3 self-start rounded text-[13px] leading-5 text-primary underline-offset-4 outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
          onClick={() =>
            form.setValue('estimatedMinutes', String(minutes), {
              shouldDirty: true,
              shouldValidate: true,
            })
          }
        >
          Lấy theo video ({minutes} phút)
        </button>
      ) : null}
      <FormField
        id={`${uid}-needed`}
        label="Bài điều kiện"
        error={errors.prerequisiteLessonId?.message}
        hint={
          choices.length
            ? 'Người học phải hoàn thành bài này trước.'
            : 'Chưa có bài nào đứng trước để chọn.'
        }
      >
        <Select
          id={`${uid}-needed`}
          disabled={choices.length === 0}
          aria-invalid={Boolean(errors.prerequisiteLessonId)}
          aria-describedby={
            errors.prerequisiteLessonId ? `${uid}-needed-error` : `${uid}-needed-hint`
          }
          {...form.register('prerequisiteLessonId')}
        >
          <option value="">Không yêu cầu</option>
          {choices.map((l) => (
            <option key={l.id} value={l.id}>
              {numbers.get(l.id)} {l.title}
            </option>
          ))}
        </Select>
      </FormField>
      <SettingSwitch
        form={form}
        name="isRequired"
        title="Bài bắt buộc"
        description="Tính vào điều kiện hoàn thành khóa."
      />
      {isVideo ? (
        <>
          <SettingSwitch
            form={form}
            name="allowSeekForward"
            title="Cho phép tua tới"
            description="Tắt thì người học không tua quá phần đã xem."
          />
          <div className="rounded-xl bg-subtle px-3.5 py-3">
            <p className="text-sm leading-[21px] font-semibold">Hoàn thành bài</p>
            <p className="mt-1 text-[13px] leading-5 text-muted-foreground">
              Khi người học xem ≥ 90% video; phần tua qua không tính. Câu hỏi giữa video không là
              điều kiện hoàn thành.
            </p>
          </div>
        </>
      ) : null}
      {lesson.type === 'SLIDES' ? (
        <div className="rounded-xl bg-subtle px-3.5 py-3">
          <p className="text-sm leading-[21px] font-semibold">Hoàn thành bài</p>
          <p className="mt-1 text-[13px] leading-5 text-muted-foreground">
            Khi người học xem tới trang cuối.
          </p>
        </div>
      ) : null}
      {lesson.type === 'QUIZ' ? (
        <div className="rounded-xl bg-subtle px-3.5 py-3">
          <p className="text-sm leading-[21px] font-semibold">Hoàn thành bài</p>
          <p className="mt-1 text-[13px] leading-5 text-muted-foreground">
            Khi điểm bài quiz (theo cách tính điểm) đạt điểm đạt.
          </p>
        </div>
      ) : null}
      <Version lesson={lesson} courseStatus={outline.courseStatus} />
    </aside>
  )
}

function SettingSwitch({
  form,
  name,
  title,
  description,
}: {
  form: UseFormReturn<LessonValues>
  name: 'isRequired' | 'allowSeekForward'
  title: string
  description: string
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
      <Controller
        control={form.control}
        name={name}
        render={({ field }) => (
          <Switch
            id={id}
            ref={field.ref}
            aria-describedby={`${id}-about`}
            checked={field.value}
            onBlur={field.onBlur}
            onCheckedChange={field.onChange}
            className="mt-0.5"
          />
        )}
      />
    </div>
  )
}

function versionText(lesson: AuthoringLesson): string {
  const published =
    lesson.publishedRevisionNo &&
    `v${lesson.publishedRevisionNo}${
      lesson.publishedAt ? ` (${formatDay(vnDay(lesson.publishedAt), true)})` : ''
    }`
  if (!lesson.revisionNo) return 'Chưa lưu nội dung nào.'
  if (lesson.revisionNo === lesson.publishedRevisionNo) return `Đang xuất bản ${published}`
  return `Bản nháp v${lesson.revisionNo} · ${
    published ? `đang xuất bản ${published}` : 'chưa xuất bản'
  }`
}

function Version({
  lesson,
  courseStatus,
}: {
  lesson: AuthoringLesson
  courseStatus: Outline['courseStatus']
}) {
  const isText = lesson.type === 'TEXT'
  const live = courseStatus === 'PUBLISHED' && lesson.status === 'PUBLISHED'
  if (!isText && !live) return null
  return (
    <div className="rounded-xl border px-3 py-2.5 text-[13px] leading-5 text-text-secondary">
      {isText ? (
        <>
          <p className="text-xs text-muted-foreground">Phiên bản</p>
          <p>{versionText(lesson)}</p>
        </>
      ) : null}
      {live ? (
        <p className={isText ? 'mt-1.5 text-muted-foreground' : 'text-muted-foreground'}>
          Tên và cài đặt có hiệu lực với người học ngay khi lưu
          {isText
            ? '; nội dung chờ lần xuất bản tới.'
            : lesson.type === 'VIDEO'
              ? '; video, câu hỏi giữa video và “Cho phép tua tới” chờ lần xuất bản tới.'
              : lesson.type === 'QUIZ'
                ? '; thiết lập và câu hỏi của quiz chờ lần xuất bản tới.'
                : '; bộ slide chờ lần xuất bản tới.'}
        </p>
      ) : null}
    </div>
  )
}
