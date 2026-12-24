import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { ArrowRight, Award } from 'lucide-react'

import coverPlaceholder from '@/assets/course/cover-placeholder.png'
import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { CourseItems } from '@/components/app/course/CourseItems'
import { formatDay, formatDuration, vnDay } from '@/components/app/course/format'
import { Pill } from '@/components/app/course/Pill'
import { ProgressBar } from '@/components/app/course/ProgressBar'
import { Button } from '@/components/ui/button'
import type { Me } from '@/features/auth/api'
import { LESSON_TYPES } from '@/features/authoring/outline/format'
import { toCatalogItem } from '@/features/catalog/items'
import { validityLabel } from '@/features/certificates/format'
import { formatTime } from '@/features/exam/format'
import type { EnrollmentRow } from '@/features/progress/api'
import { cn } from '@/lib/utils'

import { learnerHomeQuery, type HomeExam, type LearnerHome } from './api'
import { greeting, learnerSummary, nearDay } from './format'
import { CARD_LINK, CardNote, HomeCard, HomeColumns, HomeError, HomeSkeleton, ROW_LINK } from './HomeParts'

/**
 * SCR-L01 Trang chủ. Redesigned from Figma 318:15465 around what the system knows: no study
 * hours, streaks or yearly goal; what to go on with first, then what is due.
 */
export function LearnerHomePage({ me }: { me: Me }) {
  const query = useQuery(learnerHomeQuery)
  const home = query.data
  if (!home) {
    return query.isError ? <HomeError onRetry={() => void query.refetch()} /> : <HomeSkeleton />
  }
  return (
    <>
      <PageHeader title={greeting(me.displayName)} description={learnerSummary(home)} />
      <HomeColumns
        main={
          <>
            {home.resume ? (
              <Resume resume={home.resume} />
            ) : (
              <EmptyState
                title="Bạn không có khóa nào đang học"
                description="Khóa được chỉ định sẽ hiện ở đây. Bạn cũng có thể tự đăng ký một khóa trong danh mục."
                action={
                  <Button asChild size="m">
                    <Link to="/courses">Khám phá Danh mục khóa học</Link>
                  </Button>
                }
              />
            )}
            {home.todo.length ? <Todo home={home} /> : null}
          </>
        }
        side={
          <>
            <Exams exams={home.exams} />
            {home.certificateCount ? <Certificates home={home} /> : null}
          </>
        }
      />
      {home.suggestions.length ? (
        <section aria-label="Khóa học bạn có thể đăng ký" className="mt-8">
          <div className="mb-4 flex items-center justify-between gap-3">
            <h2 className="text-lg leading-[26px] font-semibold tracking-[-0.18px]">
              Khóa học mới bạn có thể đăng ký
            </h2>
            <Link to="/courses" className={CARD_LINK}>
              Xem danh mục
            </Link>
          </div>
          <CourseItems items={home.suggestions.map(toCatalogItem)} view="grid" />
        </section>
      ) : null}
    </>
  )
}

const DUE_TEXT = { OVERDUE: 'text-primary-700', DUE_SOON: 'text-warning', NONE: '' }

/** "Quá hạn từ 20/12", "Hạn 28/12"; null without a date. */
function dueLabel(row: EnrollmentRow): string | null {
  if (!row.dueDate) return null
  return `${row.dueState === 'OVERDUE' ? 'Quá hạn từ' : 'Hạn'} ${formatDay(row.dueDate)}`
}

function Resume({ resume }: { resume: NonNullable<LearnerHome['resume']> }) {
  const { enrollment: row, lesson } = resume
  const begun = row.learningStatus === 'IN_PROGRESS'
  const due = dueLabel(row)
  const action = (
    <>
      {begun ? 'Tiếp tục học' : 'Bắt đầu học'}
      <ArrowRight aria-hidden />
    </>
  )
  return (
    <section
      aria-label={begun ? 'Tiếp tục học' : 'Bắt đầu học'}
      className="flex flex-col gap-5 rounded-2xl border bg-card p-4 md:flex-row md:gap-6"
    >
      <img
        src={row.coverUrl ?? coverPlaceholder}
        alt=""
        className="aspect-video w-full shrink-0 self-start rounded-xl object-cover md:w-[288px]"
      />
      <div className="flex min-w-0 flex-1 flex-col md:pr-2">
        <div className="flex flex-wrap items-center gap-2">
          <p className="text-[13px] leading-6 font-semibold text-primary-700">
            {begun ? 'Tiếp tục học' : 'Khóa nên học trước'}
          </p>
          {row.type === 'ASSIGNED' ? <Pill tone="brand">Chỉ định</Pill> : null}
        </div>
        <h2 className="mt-1 line-clamp-2 text-xl leading-7 font-semibold tracking-[-0.2px]">
          <Link
            to="/courses/$slug"
            params={{ slug: row.courseSlug }}
            className="rounded-sm outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            {row.courseTitle}
          </Link>
        </h2>
        {lesson ? (
          <p className="mt-1 line-clamp-2 text-sm leading-[21px] text-text-secondary">
            {begun ? 'Bài tiếp theo' : 'Bài đầu tiên'}: {lesson.title} ·{' '}
            {LESSON_TYPES[lesson.type].label}
            {lesson.estimatedMinutes ? ` · ${formatDuration(lesson.estimatedMinutes)}` : ''}
          </p>
        ) : null}
        <ProgressBar
          label={`Tiến độ khóa ${row.courseTitle}`}
          pct={row.progressPct}
          className="mt-3"
        />
        <div className="mt-auto flex flex-wrap items-center gap-x-4 gap-y-2 pt-4">
          <Button asChild size="m">
            {lesson ? (
              <Link
                to="/learn/$slug/lessons/$lessonId"
                params={{ slug: row.courseSlug, lessonId: lesson.id }}
              >
                {action}
              </Link>
            ) : (
              <Link to="/courses/$slug" params={{ slug: row.courseSlug }}>
                {action}
              </Link>
            )}
          </Button>
          <p className="text-[13px] leading-5 text-muted-foreground">
            {due ? (
              <span className={cn('font-medium', DUE_TEXT[row.dueState])}>{due} · </span>
            ) : null}
            {row.completedLessonCount}/{row.lessonCount} bài đã xong
          </p>
        </div>
      </div>
    </section>
  )
}

function Todo({ home }: { home: LearnerHome }) {
  return (
    <HomeCard
      title="Khóa chưa hoàn thành"
      action={
        <Link to="/my-courses" className={CARD_LINK}>
          {home.todoCount > home.todo.length ? `Xem tất cả ${home.todoCount} khóa` : 'Xem tất cả'}
        </Link>
      }
    >
      <ul>
        {home.todo.map((row) => {
          const due = dueLabel(row)
          return (
            <li key={row.id} className="border-t">
              <Link
                to="/courses/$slug"
                params={{ slug: row.courseSlug }}
                className={cn(
                  'flex flex-col gap-x-4 gap-y-1.5 px-5 py-3 sm:flex-row sm:items-center',
                  ROW_LINK,
                )}
              >
                <img
                  src={row.coverUrl ?? coverPlaceholder}
                  alt=""
                  className="hidden h-12 w-[76px] shrink-0 rounded-lg object-cover sm:block"
                />
                <span className="min-w-0 flex-1">
                  <span className="line-clamp-2 text-sm leading-[21px] font-semibold sm:line-clamp-1">
                    {row.courseTitle}
                  </span>
                  <span className="block truncate text-[13px] leading-5 text-muted-foreground">
                    {due ? (
                      <span
                        className={cn(
                          row.dueState !== 'NONE' && 'font-medium',
                          DUE_TEXT[row.dueState],
                        )}
                      >
                        {due} ·{' '}
                      </span>
                    ) : null}
                    {row.type === 'ASSIGNED' ? 'Chỉ định' : 'Tự đăng ký'}
                  </span>
                </span>
                {row.learningStatus === 'NOT_STARTED' ? (
                  <span className="shrink-0 text-[13px] leading-5 text-muted-foreground">
                    Chưa bắt đầu
                  </span>
                ) : (
                  <ProgressBar
                    label={`Tiến độ khóa ${row.courseTitle}`}
                    pct={row.progressPct}
                    className="shrink-0 sm:w-40"
                  />
                )}
              </Link>
            </li>
          )
        })}
      </ul>
    </HomeCard>
  )
}

/** What matters about it now: when it closes while open, when it opens before that. */
function examLine(exam: HomeExam): { text: string; now: boolean } {
  const at = exam.state === 'ONGOING' ? exam.closeAt : exam.openAt
  const when = at ? `${formatTime(at)}, ${nearDay(vnDay(at)).toLowerCase()}` : null
  if (exam.taking) return { text: 'Đang làm dở, vào làm tiếp', now: true }
  if (exam.state === 'ONGOING') {
    return { text: when ? `Đang mở, đóng lúc ${when}` : 'Đang mở', now: true }
  }
  return { text: when ? `Mở lúc ${when}` : 'Chưa có lịch thi', now: false }
}

function Exams({ exams }: { exams: HomeExam[] }) {
  return (
    <HomeCard
      title="Kỳ thi"
      action={
        <Link to="/exams" className={CARD_LINK}>
          Xem tất cả
        </Link>
      }
    >
      {exams.length ? (
        <ul>
          {exams.map((exam) => {
            const line = examLine(exam)
            return (
              <li key={exam.id} className="border-t">
                <Link
                  to="/exams/$examId"
                  params={{ examId: exam.id }}
                  className={cn('block px-5 py-3', ROW_LINK)}
                >
                  <span className="line-clamp-2 text-sm leading-[21px] font-semibold">
                    {exam.title}
                  </span>
                  <span
                    className={cn(
                      'mt-0.5 block text-[13px] leading-5',
                      line.now ? 'font-medium text-primary-700' : 'text-text-secondary',
                    )}
                  >
                    {line.text}
                  </span>
                  <span className="block text-[13px] leading-5 text-muted-foreground">
                    {formatDuration(exam.durationMinutes)} · {exam.questionCount} câu · Lượt làm{' '}
                    {exam.attemptsUsed}/{exam.maxAttempts}
                  </span>
                </Link>
              </li>
            )
          })}
        </ul>
      ) : (
        <CardNote>Bạn không có kỳ thi nào đang mở hoặc sắp mở.</CardNote>
      )}
    </HomeCard>
  )
}

function Certificates({ home }: { home: LearnerHome }) {
  return (
    <HomeCard
      title="Chứng chỉ mới nhận"
      action={
        <Link to="/certificates" className={CARD_LINK}>
          Xem tất cả
        </Link>
      }
    >
      <ul>
        {home.certificates.map((cert) => (
          <li key={cert.id} className="border-t">
            <Link
              to="/certificates/$certificateId"
              params={{ certificateId: cert.id }}
              className={cn('flex items-start gap-3 px-5 py-3', ROW_LINK)}
            >
              <Award aria-hidden className="mt-0.5 size-[18px] shrink-0 text-text-secondary" />
              <span className="min-w-0">
                <span className="line-clamp-2 text-sm leading-[21px] font-semibold">
                  {cert.title}
                </span>
                <span
                  className={cn(
                    'block text-[13px] leading-5',
                    cert.state === 'EXPIRING' ? 'text-warning' : 'text-muted-foreground',
                  )}
                >
                  {validityLabel(cert)}
                </span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
      {home.expiringCertificates ? (
        <Link
          to="/certificates"
          search={{ state: 'EXPIRING' }}
          className={cn('block border-t px-5 py-3 text-[13px] leading-5 font-medium text-warning', ROW_LINK)}
        >
          {home.expiringCertificates} chứng chỉ sắp hết hạn
        </Link>
      ) : null}
    </HomeCard>
  )
}
