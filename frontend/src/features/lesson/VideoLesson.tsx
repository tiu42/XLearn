import { useQueryClient } from '@tanstack/react-query'

import { EmptyState } from '@/components/app/EmptyState'
import type { CourseDetail } from '@/features/catalog/api'
import { VideoPlayer } from '@/features/player/VideoPlayer'

import { lessonQuery, type Lesson } from './api'
import { LessonHeading } from './LessonHeading'
import { LessonNav } from './LessonNav'
import { RichText } from './RichText'
import { useVideoTracker } from './use-video-tracker'

type Props = { course: CourseDetail; lesson: Lesson; userId: string }

/** SCR-L06 Bài học video (UC-05), without the in-video questions yet. Figma 318:18213. */
export function VideoLesson({ course, lesson, userId }: Props) {
  if (!lesson.video) {
    return (
      <div className="flex flex-col gap-6">
        <EmptyState
          title="Bài này chưa có video"
          description="Giảng viên chưa tải video lên hoặc video đang được xử lý. Bạn quay lại sau nhé."
        />
        <LessonNav
          course={course}
          lessonId={lesson.id}
          completed={lesson.progressStatus === 'COMPLETED'}
        />
      </div>
    )
  }
  return <Video course={course} lesson={lesson} userId={userId} video={lesson.video} />
}

function Video({
  course,
  lesson,
  userId,
  video,
}: Props & { video: NonNullable<Lesson['video']> }) {
  const tracker = useVideoTracker({ userId, lesson, video })
  const queryClient = useQueryClient()
  // A new signed address; where to resume stays with the tracker.
  const reload = () => queryClient.refetchQueries({ queryKey: lessonQuery(lesson.id).queryKey })

  return (
    <div className="flex flex-col gap-6">
      <VideoPlayer
        src={video.url}
        durationMs={video.durationMs}
        startMs={tracker.startMs}
        reachMs={tracker.reachMs}
        canSeekAhead={tracker.canSeekAhead}
        onPlayed={tracker.onPlayed}
        onStop={tracker.onStop}
        onReload={reload}
      />
      <LessonHeading course={course} title={lesson.title} />
      {lesson.body ? (
        <div className="flex max-w-[720px] flex-col gap-4 wrap-anywhere">
          <RichText body={lesson.body} />
        </div>
      ) : null}
      <LessonNav course={course} lessonId={lesson.id} completed={tracker.completed} />
    </div>
  )
}
