import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { CircleCheck, CircleX, ClipboardCheck, Megaphone, Plus, Send, Upload } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { formatDay, vnDay } from '@/components/app/course/format'
import { Button } from '@/components/ui/button'
import { hasRole, isTrainingManager, type Me } from '@/features/auth/api'
import { formatTime } from '@/features/exam/format'
import { LEARNER_STATES } from '@/features/learners/states'
import { pct } from '@/features/reports/format'
import { cn } from '@/lib/utils'

import { teachingHomeQuery, type TeachingHome, type TeachingTask } from './api'
import { greeting, nearDay, teachingSummary } from './format'
import { CARD_LINK, CardNote, HomeCard, HomeColumns, HomeError, HomeSkeleton, ROW_LINK } from './HomeParts'

/**
 * SCR-I01 Trang chủ giảng dạy. Redesigned from Figma 346:18052: no figures on top, what waits
 * for the user comes first, each line with the page where it is done.
 */
export function TeachingHomePage({ me }: { me: Me }) {
  const query = useQuery(teachingHomeQuery)
  const home = query.data
  if (!home) {
    return query.isError ? <HomeError onRetry={() => void query.refetch()} /> : <HomeSkeleton />
  }
  const create = isTrainingManager(me) ? (
    <Button asChild size="m">
      <Link to="/teach/courses/new">
        <Plus aria-hidden />
        Tạo khóa học
      </Link>
    </Button>
  ) : null
  const nothing = home.published + home.drafts + home.exams.length + home.taskCount === 0
  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-x-4">
        <PageHeader
          title={greeting(me.displayName)}
          description={teachingSummary(home, hasRole(me, 'ADMIN'))}
        />
        {create && !nothing ? <div className="mb-6">{create}</div> : null}
      </div>
      {nothing ? (
        <EmptyState
          title="Chưa có gì để theo dõi"
          description={
            create
              ? 'Tạo khóa học đầu tiên. Khóa mới là bản nháp, người học chưa thấy.'
              : 'Khi quản lý đào tạo mời bạn soạn một khóa học hay kỳ thi, việc cần làm sẽ hiện ở đây.'
          }
          action={create}
        />
      ) : (
        <HomeColumns
          main={
            <>
              <Tasks home={home} />
              <Courses courses={home.courses} />
            </>
          }
          side={<Exams exams={home.exams} />}
        />
      )}
    </>
  )
}

// ---------- What waits for the user

const TASKS_SHOWN = 5

type TaskText = { Icon: LucideIcon; what: string; detail: string | null; action: string }

function since(at: string | null, verb: string): string | null {
  return at ? `${verb} ${nearDay(vnDay(at)).toLowerCase()}` : null
}

function taskText(task: TeachingTask): TaskText {
  switch (task.kind) {
    case 'APPROVE_COURSE':
      return {
        Icon: Send,
        what: 'Yêu cầu xuất bản chờ duyệt',
        detail: [task.person, since(task.at, 'gửi')].filter(Boolean).join(' '),
        action: 'Xem và duyệt',
      }
    case 'GRADE_EXAM':
      return {
        Icon: ClipboardCheck,
        what: `${task.count} bài thi chờ chấm`,
        detail: since(task.at, 'nộp từ'),
        action: 'Chấm bài',
      }
    case 'REQUEST_REJECTED':
      return {
        Icon: CircleX,
        what: 'Yêu cầu xuất bản bị từ chối',
        detail: [task.person, since(task.at, 'từ chối')].filter(Boolean).join(' '),
        action: 'Xem lý do',
      }
    case 'PUBLISH_RESULTS':
      return {
        Icon: Megaphone,
        what: `Chưa công bố điểm của ${task.count} bài thi`,
        detail: since(task.at, 'đóng'),
        action: 'Công bố điểm',
      }
    case 'PUBLISH_CHANGES':
      return {
        Icon: Upload,
        what: 'Có thay đổi người học chưa thấy',
        detail: since(task.at, 'sửa'),
        action: task.isOwner ? 'Xuất bản' : 'Gửi duyệt',
      }
  }
}

function TaskButton({ task, label }: { task: TeachingTask; label: string }) {
  const name = `${label}: ${task.title}`
  return (
    <Button asChild variant="outline" size="s" className="shrink-0 border-input bg-surface">
      {task.kind === 'GRADE_EXAM' ? (
        <Link
          to="/teach/exams/$examId/attempts"
          params={{ examId: task.id }}
          search={{ state: 'PENDING_GRADING' }}
          aria-label={name}
        >
          {label}
        </Link>
      ) : task.kind === 'PUBLISH_RESULTS' ? (
        <Link to="/teach/exams/$examId/attempts" params={{ examId: task.id }} aria-label={name}>
          {label}
        </Link>
      ) : (
        <Link to="/teach/courses/$courseId/content" params={{ courseId: task.id }} aria-label={name}>
          {label}
        </Link>
      )}
    </Button>
  )
}

function Tasks({ home }: { home: TeachingHome }) {
  const [all, setAll] = useState(false)
  const shown = all ? home.tasks : home.tasks.slice(0, TASKS_SHOWN)
  return (
    <HomeCard
      title="Việc cần làm"
      action={
        home.taskCount ? (
          <span className="text-sm leading-[21px] text-muted-foreground">{home.taskCount} việc</span>
        ) : null
      }
    >
      {shown.length ? (
        <ul>
          {shown.map((task) => {
            const { Icon, what, detail, action } = taskText(task)
            return (
              <li
                key={`${task.kind}:${task.id}`}
                className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t px-5 py-3"
              >
                <Icon aria-hidden className="size-[18px] shrink-0 text-text-secondary" />
                <div className="min-w-[200px] flex-1">
                  <p className="line-clamp-2 text-sm leading-[21px] font-semibold">{task.title}</p>
                  <p className="text-[13px] leading-5 text-muted-foreground">
                    {[what, detail].filter(Boolean).join(' · ')}
                  </p>
                </div>
                <TaskButton task={task} label={action} />
              </li>
            )
          })}
        </ul>
      ) : (
        <p className="flex items-center gap-2.5 border-t px-5 py-6 text-sm leading-[21px] text-text-secondary">
          <CircleCheck aria-hidden className="size-[18px] text-success" />
          Không còn việc nào chờ bạn.
        </p>
      )}
      {home.tasks.length > TASKS_SHOWN ? (
        <div className="border-t px-5 py-2 text-center">
          <Button variant="ghost" size="s" aria-expanded={all} onClick={() => setAll(!all)}>
            {all ? 'Thu gọn' : `Xem thêm ${home.tasks.length - TASKS_SHOWN} việc`}
          </Button>
        </div>
      ) : null}
    </HomeCard>
  )
}

// ---------- How the courses are doing

function Courses({ courses }: { courses: TeachingHome['courses'] }) {
  return (
    <HomeCard
      title="Tiến độ học theo khóa"
      action={
        <Link to="/teach/courses" className={CARD_LINK}>
          Xem các khóa
        </Link>
      }
    >
      {courses.length ? (
        <>
          <ul className="flex flex-wrap gap-x-5 gap-y-1 px-5 pb-3.5">
            {LEARNER_STATES.map((s) => (
              <li
                key={s.state}
                className="flex items-center gap-2 text-[13px] leading-5 text-text-secondary"
              >
                <span aria-hidden className={cn('size-2.5 rounded-[3px]', s.fill)} />
                {s.label}
              </li>
            ))}
          </ul>
          <ul>
            {courses.map((course) => (
              <CourseProgress key={course.id} course={course} />
            ))}
          </ul>
        </>
      ) : (
        <CardNote>Chưa có khóa đã xuất bản nào có người học.</CardNote>
      )}
    </HomeCard>
  )
}

function CourseProgress({ course }: { course: TeachingHome['courses'][number] }) {
  const { learners, states } = course
  const share = (n: number) => pct((n * 100) / learners)
  return (
    <li className="border-t px-5 py-3">
      <div className="flex items-baseline justify-between gap-4">
        <Link
          to="/teach/courses/$courseId/report"
          params={{ courseId: course.id }}
          className="min-w-0 truncate rounded-sm text-sm leading-[21px] font-semibold outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          {course.title}
        </Link>
        {states.overdue ? (
          <Link
            to="/teach/courses/$courseId/learners"
            params={{ courseId: course.id }}
            search={{ state: 'OVERDUE' }}
            className="shrink-0 rounded-sm text-[13px] leading-5 font-semibold text-primary-700 outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            {states.overdue} người quá hạn
          </Link>
        ) : null}
      </div>
      <div
        role="img"
        aria-label={LEARNER_STATES.map((s) => `${s.label}: ${states[s.count]}`).join(', ')}
        className="mt-2 flex h-2.5 gap-0.5 overflow-hidden rounded"
      >
        {LEARNER_STATES.filter((s) => states[s.count]).map((s) => (
          <div
            key={s.state}
            title={`${s.label}: ${states[s.count]} người (${share(states[s.count])})`}
            className={cn('min-w-1', s.fill)}
            style={{ flexGrow: states[s.count], flexBasis: 0 }}
          />
        ))}
      </div>
      <p className="mt-1.5 text-[13px] leading-5 text-muted-foreground">
        {states.completed}/{learners} người đã hoàn thành ({share(states.completed)})
      </p>
    </li>
  )
}

// ---------- The exams near

function examTime(exam: TeachingHome['exams'][number]): string {
  const ongoing = exam.state === 'ONGOING'
  const at = ongoing ? exam.closeAt : exam.openAt
  if (!at) return ongoing ? 'Đang mở, chưa đặt giờ đóng' : 'Chưa có lịch mở'
  const when = `${formatTime(at)}, ${formatDay(vnDay(at))}`
  return ongoing ? `Đang mở, đóng lúc ${when}` : `Mở lúc ${when}`
}

function Exams({ exams }: { exams: TeachingHome['exams'] }) {
  return (
    <HomeCard
      title="Kỳ thi đang và sắp mở"
      action={
        <Link to="/teach/exams" className={CARD_LINK}>
          Xem tất cả
        </Link>
      }
    >
      {exams.length ? (
        <ul>
          {exams.map((exam) => (
            <li key={exam.id} className="border-t">
              <Link
                to="/teach/exams/$examId/candidates"
                params={{ examId: exam.id }}
                className={cn('block px-5 py-3', ROW_LINK)}
              >
                <span className="line-clamp-2 text-sm leading-[21px] font-semibold">
                  {exam.title}
                </span>
                <span
                  className={cn(
                    'mt-0.5 block text-[13px] leading-5',
                    exam.state === 'ONGOING' ? 'font-medium text-success' : 'text-text-secondary',
                  )}
                >
                  {examTime(exam)}
                </span>
                <span className="block text-[13px] leading-5 text-muted-foreground">
                  {exam.state === 'ONGOING'
                    ? `${exam.submitted}/${exam.candidates} thí sinh đã nộp bài`
                    : `${exam.candidates} thí sinh`}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <CardNote>Không có kỳ thi nào đang mở hoặc sắp mở.</CardNote>
      )}
    </HomeCard>
  )
}
