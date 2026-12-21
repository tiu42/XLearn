import { useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { Pill } from '@/components/app/course/Pill'
import { Button } from '@/components/ui/button'
import type { CourseDetail } from '@/features/catalog/api'
import { lessonLabels } from '@/features/catalog/course-detail/outline'
import { CheckpointTrack } from '@/features/checkpoints/CheckpointTrack'
import { LessonHeading } from '@/features/lesson/LessonHeading'
import { ContentSkeleton, LoadFailed } from '@/features/lesson/LessonStates'
import { RichText } from '@/features/lesson/RichText'
import { VideoPlayer } from '@/features/player/VideoPlayer'
import { InfoTable } from '@/features/question/ResultParts'
import { formatDateTime, formatScore, GRADING_LABEL } from '@/features/quiz/format'
import { SlideViewer } from '@/features/slides/SlideViewer'

import { lessonPreviewQuery, type LessonPreview as Preview } from './api'

/**
 * UC-15 step 5: one lesson as learners see it, drafts too, in any order. Nothing is recorded:
 * a quiz shows its settings only and in-video questions are just marks on the video.
 */
export function LessonPreview({
  course,
  lessonId,
  onOpen,
  onBack,
  change = (preview) => preview,
}: {
  course: CourseDetail
  lessonId: string
  onOpen: (lessonId: string) => void
  /** To the course page; left out when it did not come from there. */
  onBack?: () => void
  /** Puts what is being edited over what is saved. */
  change?: (preview: Preview) => Preview
}) {
  const query = useQuery(lessonPreviewQuery(lessonId))
  const lessons = course.modules.flatMap((m) => m.lessons)
  const index = lessons.findIndex((l) => l.id === lessonId)
  const previous = lessons[index - 1]
  const next = lessons[index + 1]

  return (
    <div className="mx-auto flex max-w-[860px] flex-col gap-6">
      <div className="flex flex-wrap items-center gap-3">
        {onBack ? (
          <Button variant="outline" size="s" className="border-input bg-surface" onClick={onBack}>
            <ArrowLeft aria-hidden />
            Về trang khóa học
          </Button>
        ) : null}
        <span className="text-[13px] leading-5 text-muted-foreground">
          {lessonLabels(course).get(lessonId)}
        </span>
        {lessons[index]?.isDraft ? <Pill tone="warning">Nháp</Pill> : null}
      </div>
      {query.data ? (
        <LessonContent
          key={lessonId}
          heading={<LessonHeading course={course} title={change(query.data).lesson.title} />}
          preview={change(query.data)}
          onReload={() => query.refetch()}
        />
      ) : query.isError ? (
        <LoadFailed onRetry={() => void query.refetch()} />
      ) : (
        <ContentSkeleton />
      )}
      <nav aria-label="Chuyển bài" className="flex flex-wrap justify-between gap-3 border-t pt-5">
        {previous ? (
          <Button
            variant="outline"
            size="m"
            className="border-input bg-surface"
            onClick={() => onOpen(previous.id)}
          >
            <ArrowLeft aria-hidden />
            Bài trước
          </Button>
        ) : (
          <span />
        )}
        {next ? (
          <Button
            variant="outline"
            size="m"
            className="border-input bg-surface"
            onClick={() => onOpen(next.id)}
          >
            Bài tiếp theo
            <ArrowRight aria-hidden />
          </Button>
        ) : null}
      </nav>
    </div>
  )
}

export function LessonContent({
  heading,
  preview: { lesson, slides, quiz },
  onReload,
}: {
  heading?: ReactNode
  preview: Preview
  /** New signed addresses. */
  onReload: () => Promise<unknown>
}) {
  const [slideNo, setSlideNo] = useState(1)
  const body = lesson.body ? (
    <div className="flex max-w-[720px] flex-col gap-4 wrap-anywhere">
      <RichText body={lesson.body} />
    </div>
  ) : null

  if (lesson.type === 'SLIDES') {
    return (
      <>
        {slides.length ? (
          <SlideViewer
            slides={slides}
            slideNo={Math.min(slideNo, slides.length)}
            onSlideChange={setSlideNo}
            onReload={onReload}
          />
        ) : (
          <Nothing title="Bài này chưa có slide" />
        )}
        {heading}
        {body}
      </>
    )
  }
  if (lesson.type === 'VIDEO') {
    const { video } = lesson
    return (
      <>
        {video ? (
          <VideoPlayer
            src={video.url}
            durationMs={video.durationMs}
            startMs={0}
            reachMs={video.durationMs}
            canSeekAhead
            onPlayed={() => {}}
            onStop={() => {}}
            onReload={onReload}
            markers={<CheckpointTrack markers={video.checkpoints} durationMs={video.durationMs} />}
          />
        ) : (
          <Nothing title="Bài này chưa có video" />
        )}
        {video?.checkpoints.length ? (
          <p className="-mt-3 text-[13px] leading-5 text-muted-foreground">
            Video có {video.checkpoints.length} câu hỏi giữa video, đánh dấu trên thanh thời gian.
            Khi xem trước, video không dừng lại để hỏi.
          </p>
        ) : null}
        {heading}
        {body}
      </>
    )
  }
  if (lesson.type === 'QUIZ') {
    return (
      <>
        {heading}
        {body}
        {quiz ? (
          <InfoTable
            rows={[
              ['Số câu hỏi', quiz.questionCount],
              [
                'Thời gian làm bài',
                quiz.timeLimitMinutes
                  ? `${quiz.timeLimitMinutes} phút cho mỗi lượt`
                  : 'Không giới hạn',
              ],
              ['Số lượt được phép', quiz.maxAttempts ?? 'Không giới hạn'],
              ['Cách tính điểm', GRADING_LABEL[quiz.gradingMethod]],
              ['Điểm đạt', `${formatScore(quiz.passScore)} / ${formatScore(quiz.totalPoints)}`],
              ['Mở lúc', quiz.opensAt ? formatDateTime(quiz.opensAt) : 'Không giới hạn'],
              ['Đóng lúc', quiz.closesAt ? formatDateTime(quiz.closesAt) : 'Không giới hạn'],
            ]}
          />
        ) : (
          <Nothing title="Bài quiz chưa được thiết lập" />
        )}
      </>
    )
  }
  return (
    <>
      {heading}
      {body ?? <Nothing title="Bài này chưa có nội dung" />}
    </>
  )
}

const Nothing = ({ title }: { title: string }) => (
  <EmptyState title={title} description="Người học cũng sẽ thấy bài trống như vậy." />
)
