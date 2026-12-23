import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import { ArrowRight } from 'lucide-react'

import { formatInstructors } from '@/components/app/course/format'
import { Pill } from '@/components/app/course/Pill'
import { EmptyState } from '@/components/app/EmptyState'
import { Button } from '@/components/ui/button'
import type { CourseDetail } from '@/features/catalog/api'
import type { Lesson } from '@/features/lesson/api'
import { LessonNav } from '@/features/lesson/LessonNav'
import { ContentSkeleton, LoadFailed } from '@/features/lesson/LessonStates'
import { RichText } from '@/features/lesson/RichText'
import { formatRemaining, useCountdown } from '@/features/question/use-countdown'
import { ApiError, errorMessage } from '@/lib/problem'
import { ActionBox, InfoTable, SectionTitle } from '@/features/question/ResultParts'

import { quizIntroQuery, useStartAttempt, type QuizAttemptRow, type QuizIntro as Intro } from './api'
import {
  formatDateTime,
  formatScore,
  formatSpent,
  formatTimeDate,
  GRADING_LABEL,
} from './format'
import { QuizTitle } from './QuizParts'

/**
 * SCR-L08 intro (UC-08 step 1; Figma 328:14269, 328:14414, 328:14573, 328:14746): settings,
 * previous attempts, and the way in. It sits in the lesson frame, with its outline.
 */
export function QuizIntro({ course, lesson }: { course: CourseDetail; lesson: Lesson }) {
  const query = useQuery(quizIntroQuery(lesson.id))
  const intro = query.data
  const outline = course.modules.flatMap((m) => m.lessons).find((l) => l.id === lesson.id)

  if (!intro) {
    if (!query.isError) return <ContentSkeleton />
    return query.error instanceof ApiError && query.error.status === 404 ? (
      <EmptyState
        title="Bài quiz chưa sẵn sàng"
        description="Giảng viên chưa thiết lập bài quiz này. Bạn quay lại sau nhé."
      />
    ) : (
      <LoadFailed onRetry={() => void query.refetch()} />
    )
  }

  const instructors = formatInstructors(course.instructors.map((i) => i.fullName))
  const now = Date.parse(intro.serverNow)
  const notOpen = intro.cannotStartReason === 'NOT_OPEN_YET'
  const closed = intro.cannotStartReason === 'CLOSED'
  return (
    <div className="flex flex-col gap-6">
      <QuizTitle title={lesson.title}>
        {['Quiz', `${intro.questionCount} câu`, instructors && `Giảng viên: ${instructors}`]
          .filter(Boolean)
          .join(' · ')}
      </QuizTitle>

      {intro.opensAt || intro.closesAt ? (
        <div className="flex flex-wrap items-center gap-x-6 gap-y-1 text-[13px] leading-5 text-text-secondary">
          {intro.opensAt ? (
            <p>
              <span className="font-semibold text-foreground">Mở:</span>{' '}
              {formatDateTime(intro.opensAt)}
            </p>
          ) : null}
          {intro.closesAt ? (
            <p>
              <span className="font-semibold text-foreground">Đóng:</span>{' '}
              {formatDateTime(intro.closesAt)}
            </p>
          ) : null}
          {notOpen ? <Pill>Chưa mở</Pill> : null}
          {closed || (intro.closesAt && Date.parse(intro.closesAt) <= now) ? (
            <Pill>Đã đóng</Pill>
          ) : null}
        </div>
      ) : null}

      {lesson.body ? (
        <div className="max-w-[720px] text-[15px] leading-6 text-text-secondary">
          <RichText body={lesson.body} />
        </div>
      ) : null}

      <section className="flex flex-col gap-3">
        <SectionTitle>Thông tin quiz</SectionTitle>
        <InfoTable
          rows={[
            [
              'Thời gian làm bài',
              intro.timeLimitMinutes
                ? `${intro.timeLimitMinutes} phút cho mỗi lượt`
                : 'Không giới hạn',
            ],
            ['Số lượt được phép', intro.maxAttempts ?? 'Không giới hạn'],
            ['Cách tính điểm', GRADING_LABEL[intro.gradingMethod]],
            ['Điểm đạt', `${formatScore(intro.passScore)} / ${formatScore(intro.totalPoints)}`],
          ]}
        />
      </section>

      <section className="flex flex-col gap-3">
        <SectionTitle>Tóm tắt các lượt làm trước</SectionTitle>
        {intro.attempts.length ? (
          <AttemptTable intro={intro} course={course} lessonId={lesson.id} />
        ) : (
          <p className="text-sm leading-[21px] text-text-secondary">Bạn chưa làm lượt nào.</p>
        )}
      </section>

      <StartBox
        intro={intro}
        receivedAt={query.dataUpdatedAt}
        onTimeUp={() => void query.refetch()}
        course={course}
        lessonId={lesson.id}
      />

      <LessonNav
        course={course}
        lessonId={lesson.id} attachments={lesson.attachments}
        completed={outline?.progressStatus === 'COMPLETED' || lesson.progressStatus === 'COMPLETED'}
      />
    </div>
  )
}

function AttemptTable({
  intro,
  course,
  lessonId,
}: {
  intro: Intro
  course: CourseDetail
  lessonId: string
}) {
  const head = 'text-xs leading-4 font-medium text-muted-foreground'
  return (
    <div className="overflow-x-auto rounded-xl border">
      <table className="w-full min-w-[560px] text-left text-sm leading-[21px]">
        <thead className="border-b bg-background">
          <tr>
            <th scope="col" className={`w-[88px] px-4 py-2.5 ${head}`}>
              Lượt
            </th>
            <th scope="col" className={`py-2.5 ${head}`}>
              Trạng thái
            </th>
            <th scope="col" className={`w-[120px] py-2.5 ${head}`}>
              Thời gian làm
            </th>
            <th scope="col" className={`w-[96px] py-2.5 ${head}`}>
              Điểm / {formatScore(intro.totalPoints)}
            </th>
            <th scope="col" className={`w-[96px] px-4 py-2.5 text-right ${head}`}>
              Xem lại
            </th>
          </tr>
        </thead>
        <tbody>
          {intro.attempts.map((attempt) => (
            <AttemptRow key={attempt.id} attempt={attempt} course={course} lessonId={lessonId} />
          ))}
        </tbody>
      </table>
    </div>
  )
}

function AttemptRow({
  attempt,
  course,
  lessonId,
}: {
  attempt: QuizAttemptRow
  course: CourseDetail
  lessonId: string
}) {
  const done = attempt.status === 'SUBMITTED' && attempt.submittedAt
  return (
    <tr className="border-b bg-surface last:border-b-0">
      <td className="px-4 py-3">Lượt {attempt.attemptNo}</td>
      <td className="py-3 text-text-secondary">
        {done ? (
          `${attempt.autoSubmitted ? 'Tự nộp khi hết giờ' : 'Đã nộp'} · ${formatDateTime(attempt.submittedAt!, false)}`
        ) : (
          <Pill tone="warning">Đang làm</Pill>
        )}
      </td>
      <td className="py-3">{done ? formatSpent(attempt.startedAt, attempt.submittedAt!) : '–'}</td>
      <td className="py-3">{attempt.score !== null ? formatScore(attempt.score) : '–'}</td>
      <td className="px-4 py-3 text-right">
        {done ? (
          <Link
            to="/learn/$slug/lessons/$lessonId/attempts/$attemptId/review"
            params={{ slug: course.slug, lessonId, attemptId: attempt.id }}
            className="rounded font-semibold text-primary-700 outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            Xem lại
          </Link>
        ) : null}
      </td>
    </tr>
  )
}

/** The way in: start, continue, or why not (UC-08 1a, 1b). */
function StartBox({
  intro,
  receivedAt,
  onTimeUp,
  course,
  lessonId,
}: {
  intro: Intro
  receivedAt: number
  /** The server submits the attempt in progress: read the intro again. */
  onTimeUp: () => void
  course: CourseDetail
  lessonId: string
}) {
  const navigate = useNavigate()
  const start = useStartAttempt(lessonId, course.slug)
  const remaining = useCountdown(intro.inProgressDeadlineAt, intro.serverNow, receivedAt, onTimeUp)
  const open = (attemptId: string) =>
    navigate({
      to: '/learn/$slug/lessons/$lessonId/attempts/$attemptId',
      params: { slug: course.slug, lessonId, attemptId },
    })

  if (intro.inProgressAttemptId) {
    const attemptId = intro.inProgressAttemptId
    return (
      <ActionBox
        title={
          remaining !== null
            ? `Bạn đang có một lượt làm dở · còn ${formatRemaining(remaining)}`
            : 'Bạn đang có một lượt làm dở'
        }
        description="Đồng hồ vẫn chạy khi bạn rời trang; hết giờ, bài được nộp với các câu đã lưu."
        action={
          <Button size="m" onClick={() => void open(attemptId)}>
            Tiếp tục làm bài
            <ArrowRight />
          </Button>
        }
      />
    )
  }

  const reason = intro.cannotStartReason
  if (reason) {
    const text = {
      NO_QUESTIONS: ['Bài quiz chưa có câu hỏi', 'Giảng viên chưa thêm câu hỏi. Bạn quay lại sau nhé.'],
      NOT_OPEN_YET: [
        `Quiz mở lúc ${intro.opensAt ? formatTimeDate(intro.opensAt) : ''}`,
        'Bạn quay lại khi quiz mở để làm bài.',
      ],
      CLOSED: [
        `Quiz đã đóng lúc ${intro.closesAt ? formatTimeDate(intro.closesAt) : ''}`,
        'Không thể bắt đầu lượt mới.',
      ],
      NO_ATTEMPTS_LEFT: [
        `Bạn đã dùng hết ${intro.maxAttempts ?? ''} lượt làm bài`,
        intro.grade !== null
          ? `Điểm bài quiz: ${formatScore(intro.grade)} / ${formatScore(intro.totalPoints)} (${GRADING_LABEL[intro.gradingMethod].toLowerCase()}).`
          : undefined,
      ],
    }[reason]
    return (
      <ActionBox
        title={text[0]}
        description={text[1]}
        action={
          reason === 'NOT_OPEN_YET' ? (
            <Pill>Chưa mở</Pill>
          ) : reason === 'CLOSED' ? (
            <Pill>Đã đóng</Pill>
          ) : reason === 'NO_ATTEMPTS_LEFT' ? (
            <Pill>Hết lượt</Pill>
          ) : null
        }
      />
    )
  }

  const again = intro.attempts.length > 0
  const limit = intro.timeLimitMinutes
  return (
    <ActionBox
      title={again ? 'Sẵn sàng làm lại bài?' : 'Sẵn sàng làm bài?'}
      description={
        start.isError ? (
          <span role="alert" className="text-primary-700">
            {errorMessage(start.error)}
          </span>
        ) : (
          [
            limit ? `Đồng hồ ${limit} phút bắt đầu khi bạn bấm ${again ? 'Làm lại bài' : 'Bắt đầu làm bài'}.` : null,
            intro.attemptsLeft !== null ? `Còn ${intro.attemptsLeft} lượt.` : null,
          ]
            .filter(Boolean)
            .join(' ') || undefined
        )
      }
      action={
        <Button
          size="m"
          disabled={start.isPending}
          onClick={() => start.mutate(undefined, { onSuccess: (attempt) => void open(attempt.id) })}
        >
          {again ? 'Làm lại bài' : 'Bắt đầu làm bài'}
          <ArrowRight />
        </Button>
      }
    />
  )
}
