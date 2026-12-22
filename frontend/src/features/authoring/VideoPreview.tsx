import { useEffect, useRef, useState } from 'react'
import { RotateCcw } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { CheckpointOverlay } from '@/features/checkpoints/CheckpointOverlay'
import { CheckpointTrack } from '@/features/checkpoints/CheckpointTrack'
import { useCheckpoints, type CheckpointSource } from '@/features/checkpoints/useCheckpoints'
import { VideoPlayer, type PlayerHandle } from '@/features/player/VideoPlayer'

import type { LessonPreview } from './api'

type Video = NonNullable<LessonPreview['lesson']['video']>
type Question = LessonPreview['checkpointQuestions'][number]
type Props = { video: Video; questions: Question[]; onReload: () => Promise<unknown> }

const KEYS = 'ABCDEFGH'

function shuffled<T>(items: T[]): T[] {
  const result = [...items]
  for (let i = result.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[result[i], result[j]] = [result[j], result[i]]
  }
  return result
}

/** Asks and grades here, as the server does for learners (quizzes/checkpoints.py); keeps nothing. */
function localSource(markers: Video['checkpoints'], questions: Question[]): CheckpointSource {
  const byId = new Map(
    questions.map(({ checkpointId, showExplanation, question }) => [
      checkpointId,
      {
        showExplanation,
        question,
        options: (question.type === 'TRUE_FALSE'
          ? question.options
          : shuffled(question.options)
        ).map((option, i) => ({ ...option, key: KEYS[i] })),
      },
    ]),
  )
  function find(id: string) {
    const marker = markers.find((m) => m.id === id)
    const asked = byId.get(id)
    if (!marker || !asked) throw new Error(`No question for checkpoint ${id}`)
    return { marker, ...asked }
  }
  return {
    fetchQuestion: async (id) => {
      const { marker, question, options } = find(id)
      return {
        checkpointId: id,
        atMs: marker.atMs,
        allowSkip: marker.allowSkip,
        question: {
          questionVersionId: id, // one not published has no version yet; not shown anywhere
          type: question.type,
          stem: question.stem,
          options: options.map(({ key, text }) => ({ key, text })),
        },
        previous: null,
      }
    },
    answer: async (id, { attemptId, selectedKeys, skipped }) => {
      const { showExplanation, question, options } = find(id)
      if (skipped) {
        return {
          attemptId,
          skipped: true,
          isCorrect: null,
          selectedKeys: [],
          correctKeys: [],
          explanation: null,
        }
      }
      const chosen = [...(selectedKeys ?? [])].sort()
      const correct = options.filter((o) => o.isCorrect).map((o) => o.key)
      return {
        attemptId,
        skipped: false,
        isCorrect: chosen.join() === correct.join(),
        selectedKeys: chosen,
        correctKeys: correct,
        explanation: showExplanation ? question.explanation : null,
      }
    },
  }
}

/**
 * A video lesson as learners see it, stopping to ask its in-video questions (UC-15 step 5).
 * Answers stay here. The video can be moved freely, but not past a question that must be answered.
 */
export function VideoPreview(props: Props) {
  const [run, setRun] = useState(0)
  // Other questions, or asking again, start from the beginning.
  const content = JSON.stringify([props.video.checkpoints, props.questions])
  return (
    <Run key={`${run}:${content}`} {...props} again={run > 0} onAgain={() => setRun(run + 1)} />
  )
}

function Run({
  video,
  questions,
  onReload,
  again,
  onAgain,
}: Props & { again: boolean; onAgain: () => void }) {
  const player = useRef<PlayerHandle>(null)
  const [source] = useState(() => localSource(video.checkpoints, questions))
  const checkpoints = useCheckpoints({
    initial: video.checkpoints,
    completedAtStart: false,
    player,
    sync: async () => {},
    source,
  })
  const count = video.checkpoints.length

  // The button pressed is gone with the run before.
  useEffect(() => {
    if (again) player.current?.focus()
  }, [again])

  return (
    <>
      <VideoPlayer
        ref={player}
        src={video.url}
        captions={video.captions}
        durationMs={video.durationMs}
        startMs={0}
        reachMs={video.durationMs}
        canSeekAhead
        onPlayed={checkpoints.onPlayed}
        onStop={() => {}}
        onReload={onReload}
        locked={checkpoints.busy}
        stopBefore={checkpoints.stopBefore}
        markers={<CheckpointTrack markers={checkpoints.markers} durationMs={video.durationMs} />}
        overlay={(fullscreen) =>
          checkpoints.asking ? (
            <CheckpointOverlay
              asking={checkpoints.asking}
              fullscreen={fullscreen}
              onChoose={checkpoints.choose}
              onSubmit={checkpoints.submit}
              onSkip={checkpoints.skip}
              onRetry={checkpoints.retry}
              onProceed={checkpoints.proceed}
              onRewatch={checkpoints.rewatch}
            />
          ) : null
        }
      />
      {count > 0 ? (
        <div className="-mt-3 flex min-h-10 flex-wrap items-center justify-between gap-x-4 gap-y-2">
          <p className="text-[13px] leading-5 text-muted-foreground">
            Video có {count} câu hỏi giữa video. Câu trả lời khi xem trước không được ghi lại.
          </p>
          {checkpoints.markers.some((m) => m.state !== 'PENDING') && !checkpoints.busy ? (
            <Button type="button" variant="ghost" size="s" onClick={onAgain}>
              <RotateCcw aria-hidden />
              Hỏi lại từ đầu
            </Button>
          ) : null}
        </div>
      ) : null}
    </>
  )
}
