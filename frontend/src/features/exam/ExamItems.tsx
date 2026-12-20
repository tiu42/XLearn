import { Link } from '@tanstack/react-router'
import { ArrowRight, Calendar, ChartColumn, ClipboardCheck, Clock } from 'lucide-react'

import coverPlaceholder from '@/assets/exam/cover-placeholder.png'
import { MetaList } from '@/components/app/course/CourseItems'
import { formatDuration } from '@/components/app/course/format'
import { Pill } from '@/components/app/course/Pill'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

import type { MyExamRow } from './api'
import { scheduleLabel } from './format'

/** Figma "Exam Row" (131:1233), with one "Xem kỳ thi" button instead of its actions. */
function ExamRowItem({ exam }: { exam: MyExamRow }) {
  return (
    // Below sm the button goes under the text, which would otherwise be squeezed beside it.
    <li className="relative flex min-h-[147px] flex-col gap-4 rounded-2xl border bg-card p-4 transition-shadow hover:shadow-md sm:flex-row sm:items-center sm:gap-6">
      <img
        src={coverPlaceholder}
        alt=""
        className="hidden h-[100px] w-40 shrink-0 rounded-xl object-cover sm:block"
      />
      <div className="flex min-w-0 flex-1 flex-col gap-2">
        {exam.courseCode ? (
          <div className="flex flex-wrap gap-1.5">
            <Pill>{exam.courseCode}</Pill>
          </div>
        ) : null}
        <h2 className="text-base leading-6 font-semibold">
          {/* Covers the row, so the whole row opens the exam with one link in the tab order. */}
          <Link
            to="/exams/$examId"
            params={{ examId: exam.id }}
            className="outline-none after:absolute after:inset-0 after:rounded-2xl focus-visible:after:ring-3 focus-visible:after:ring-ring/50"
          >
            {exam.title}
          </Link>
        </h2>
        <MetaList
          items={[
            { icon: <Calendar />, text: scheduleLabel(exam) },
            { icon: <Clock />, text: formatDuration(exam.durationMinutes) },
            { icon: <ClipboardCheck />, text: `${exam.questionCount} câu` },
            { icon: <ChartColumn />, text: `Lượt làm ${exam.attemptsUsed}/${exam.maxAttempts}` },
          ]}
        />
      </div>
      {/* Above the link that covers the row. The title already is that link for keyboards. */}
      <Button asChild size="s" className="relative shrink-0 self-start sm:self-auto">
        <Link to="/exams/$examId" params={{ examId: exam.id }} tabIndex={-1} aria-hidden>
          Xem kỳ thi
          <ArrowRight />
        </Link>
      </Button>
    </li>
  )
}

export function ExamItems({ exams, stale }: { exams: MyExamRow[]; stale?: boolean }) {
  return (
    <ul aria-busy={stale} className={cn('flex flex-col gap-3', stale && 'opacity-60 transition-opacity')}>
      {exams.map((exam) => (
        <ExamRowItem key={exam.id} exam={exam} />
      ))}
    </ul>
  )
}

/** 5.10: nothing at all during the first 300 ms. */
export function ExamItemsSkeleton() {
  return (
    <div
      role="status"
      aria-label="Đang tải danh sách kỳ thi"
      className="flex animate-in flex-col gap-3 delay-300 fill-mode-both fade-in-0"
    >
      {Array.from({ length: 4 }, (_, i) => (
        <div key={i} className="h-[147px] animate-pulse rounded-2xl border bg-subtle" />
      ))}
    </div>
  )
}
