import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { CircleAlert } from 'lucide-react'

import { StatCards } from '@/components/app/StatCards'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

import { courseReportQuery, type CourseOverview } from './api'
import { decimal, pct, videoTime } from './format'
import { RateCard } from './RateList'
import type { ReportSearch } from './search'

function cards(stats: CourseOverview['stats'] | undefined) {
  return [
    {
      label: 'Đang tham gia',
      value: stats?.learners,
      caption: stats ? `${stats.assigned} chỉ định · ${stats.selfEnrolled} tự đăng ký` : '',
    },
    {
      label: 'Đã hoàn thành',
      value: stats?.completed,
      caption: stats ? `${pct(stats.completedPct)} người tham gia` : '',
    },
    {
      label: 'Điểm quiz trung bình',
      value: stats ? (stats.quizAverage === null ? '—' : `${decimal(stats.quizAverage)} / 10`) : undefined,
      caption: stats ? `${stats.quizCount} quiz · ${stats.quizAttempts} lượt` : '',
    },
    {
      label: 'Đạt kỳ thi',
      value: stats ? (stats.examPassedPct === null ? '—' : pct(stats.examPassedPct)) : undefined,
      caption: stats ? `${stats.examGraded} người có bài đã chấm` : '',
    },
  ]
}

const CELL = 'px-5 py-3 align-middle'

/** Figma 351:19203, without the AI topics (later phase). */
export function OverviewTab({ courseId, search }: { courseId: string; search: ReportSearch }) {
  const query = useQuery(courseReportQuery(courseId, search))
  const report = query.data
  if (query.isError && !report) {
    return (
      <Alert variant="destructive">
        <AlertDescription className="flex items-center gap-3">
          Không tải được báo cáo.
          <Button size="s" variant="outline" onClick={() => void query.refetch()}>
            Thử lại
          </Button>
        </AlertDescription>
      </Alert>
    )
  }
  return (
    <div className={cn('flex flex-col gap-5', query.isPlaceholderData && 'opacity-60')}>
      <StatCards cards={cards(report?.stats)} />
      {report?.warnings.map((w) => (
        <Alert key={w.lessonId} variant="warning" className="-mt-2">
          <CircleAlert />
          <AlertDescription className="flex flex-wrap items-center justify-between gap-3 text-[13px] leading-5">
            <span>
              Quiz “{w.title}” có {w.attempts} lượt làm bị rút thiếu câu: chủ đề không còn đủ câu
              hỏi đã duyệt.
            </span>
            <Button asChild size="s" variant="outline" className="bg-surface">
              <Link to="/teach/courses/$courseId/questions" params={{ courseId }}>
                Mở ngân hàng câu hỏi
              </Link>
            </Button>
          </AlertDescription>
        </Alert>
      ))}
      {report ? (
        <>
          <div className="grid gap-5 lg:grid-cols-2">
            <RateCard
              title="Hoàn thành theo bài"
              empty="Khóa chưa có bài đã xuất bản."
              rows={report.lessons.map((l) => ({
                key: l.lessonId,
                label: l.title,
                pct: l.completedPct,
                hint: `${l.completed} người hoàn thành`,
              }))}
            />
            <RateCard
              title="Tỉ lệ đúng theo topic"
              description="Gộp quiz và câu hỏi giữa video"
              empty="Chưa có câu trả lời nào gắn topic."
              rows={report.topics.map((t) => ({
                key: t.topicId,
                label: t.name,
                pct: t.correctPct,
                hint: `${t.answers} câu trả lời`,
              }))}
            />
          </div>
          <HardQuestions questions={report.questions} />
        </>
      ) : (
        <div className="h-80 animate-pulse rounded-2xl bg-subtle" aria-hidden />
      )}
    </div>
  )
}

function HardQuestions({ questions }: { questions: CourseOverview['questions'] }) {
  return (
    <section className="overflow-hidden rounded-2xl border bg-card">
      <h2 className="px-5 pt-5 pb-3 text-base leading-6 font-semibold">
        Câu sai / bỏ qua nhiều nhất
      </h2>
      {questions.length === 0 ? (
        <p className="px-5 pb-6 text-sm text-muted-foreground">Chưa có câu nào bị trả lời sai.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <thead className="bg-subtle text-left text-[13px] text-muted-foreground">
              <tr>
                <th className={cn(CELL, 'py-2.5 font-medium')}>Câu hỏi</th>
                <th className={cn(CELL, 'py-2.5 font-medium')}>Ở đâu</th>
                <th className={cn(CELL, 'py-2.5 text-right font-medium')}>Lượt trả lời</th>
                <th className={cn(CELL, 'py-2.5 text-right font-medium')}>Sai</th>
                <th className={cn(CELL, 'py-2.5 text-right font-medium')}>Bỏ qua</th>
              </tr>
            </thead>
            <tbody>
              {questions.map((q) => (
                <tr key={`${q.questionId}-${q.lessonId}-${q.atMs ?? ''}`} className="border-t">
                  <td className={cn(CELL, 'max-w-0 w-1/2')}>
                    <span className="line-clamp-2">{q.stem}</span>
                  </td>
                  <td className={CELL}>
                    {q.lessonTitle}
                    {q.source === 'IN_VIDEO' && q.atMs !== null ? (
                      <span className="text-muted-foreground"> · {videoTime(q.atMs)}</span>
                    ) : null}
                  </td>
                  <td className={cn(CELL, 'text-right')}>{q.answers}</td>
                  <td className={cn(CELL, 'text-right font-semibold text-primary-700')}>
                    {pct(q.wrongPct)}
                  </td>
                  <td className={cn(CELL, 'text-right')}>
                    {q.source === 'IN_VIDEO' ? pct(q.skippedPct) : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
