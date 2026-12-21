import { useEffect, useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Check, CircleAlert, CirclePlay } from 'lucide-react'

import { ProgressBar } from '@/components/app/course/ProgressBar'
import { Alert, AlertDescription } from '@/components/ui/alert'
import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { updatedLabel } from '@/features/authoring/format'
import { outlineQuery, refreshContent } from '@/features/authoring/outline/api'
import { spokenTime } from '@/features/player/spans'
import { VideoPlayer } from '@/features/player/VideoPlayer'
import { errorMessage } from '@/lib/problem'

import type { AuthoringLesson } from '../api'
import { Card, DropZone, FileRow, Uploading } from '../upload/parts'
import { sizeLabel } from '../upload/size'
import type { Upload } from '../upload/useUpload'
import { useMedia, useSetVideo, type MediaAsset } from './api'
import { ACCEPT } from './useVideoUpload'

const FAILURES: Record<string, string> = {
  UNREADABLE: 'Không đọc được tệp này: tệp hỏng hoặc không phải video. Hãy tải lên tệp khác.',
  NO_VIDEO: 'Tệp này chỉ có âm thanh, không có hình. Hãy tải lên tệp khác.',
  PROCESSING_FAILED: 'Không xử lý được video này. Hãy thử tải lên lại hoặc chọn tệp khác.',
}

/** The video of a lesson (UC-16 2a; Figma 336:14671, without the transcript). */
export function VideoPanel({
  lesson,
  upload,
  onVideo,
}: {
  lesson: AuthoringLesson
  upload: Upload
  /** The lesson has another video, or its video has been processed. */
  onVideo: (lesson: Pick<AuthoringLesson, 'video' | 'publishedVideo'>, isReady: boolean) => void
}) {
  const inputRef = useRef<HTMLInputElement>(null)
  const { running, problem } = upload
  const { video, publishedVideo } = lesson
  const pick = () => inputRef.current?.click()

  return (
    <div className="flex flex-col gap-4">
      <input
        ref={inputRef}
        type="file"
        accept={ACCEPT}
        aria-label="Tệp video"
        className="sr-only"
        tabIndex={-1}
        onChange={(event) => {
          const file = event.target.files?.[0]
          event.target.value = '' // the same file can be chosen again
          if (file) upload.start(file)
        }}
      />
      {problem ? (
        <Alert variant="warning">
          <CircleAlert />
          <AlertDescription className="text-[13px] leading-5">{problem}</AlertDescription>
        </Alert>
      ) : null}
      {running ? <Uploading
          Icon={CirclePlay}
          label="Tải video lên"
          upload={running} onCancel={upload.cancel} /> : null}
      {video ? (
        <CurrentVideo
          key={video.id}
          lesson={lesson}
          asset={video}
          busy={running !== null}
          onReplace={pick}
          onReady={(asset) => onVideo({ video: asset, publishedVideo }, true)}
          onDropped={(next) => onVideo(next, false)}
        />
      ) : running ? null : (
        <DropZone
          title="Kéo video vào đây hoặc chọn tệp"
          hint="MP4, MOV, WebM hoặc MKV, tối đa 4 GB"
          button="Chọn video"
          onPick={pick} onFile={upload.start} />
      )}
    </div>
  )
}

function CurrentVideo({
  lesson,
  asset: initial,
  busy,
  onReplace,
  onReady,
  onDropped,
}: {
  lesson: AuthoringLesson
  asset: MediaAsset
  busy: boolean
  onReplace: () => void
  onReady: (asset: MediaAsset) => void
  onDropped: (lesson: AuthoringLesson) => void
}) {
  const queryClient = useQueryClient()
  const { data: asset, refetch } = useMedia(initial)
  const { publishedVideo, courseId } = lesson
  const isNew = asset.id !== publishedVideo?.id
  // Learners have another one until the next publishing.
  const kept = isNew && lesson.status === 'PUBLISHED' ? publishedVideo : null

  // Processed while the page was open.
  const wasStatus = useRef(initial.status)
  const tell = useRef(onReady)
  useEffect(() => {
    tell.current = onReady
  })
  useEffect(() => {
    if (wasStatus.current === asset.status) return
    wasStatus.current = asset.status
    void queryClient.invalidateQueries({ queryKey: outlineQuery(courseId).queryKey })
    refreshContent(queryClient)
    if (asset.status === 'READY') tell.current(asset)
  }, [asset, courseId, queryClient])

  return (
    <>
      <Card>
        <FileRow
          Icon={CirclePlay}
          name={asset.originalFilename ?? 'Video của bài'}
          detail={[
            sizeLabel(asset.sizeBytes),
            asset.durationMs && spokenTime(asset.durationMs),
            `tải lên ${updatedLabel(asset.createdAt)}`,
          ]
            .filter(Boolean)
            .join(' · ')}
        >
          {isNew && publishedVideo ? (
            <DropDraft lesson={lesson} disabled={busy} onDropped={onDropped} />
          ) : null}
          <Button type="button" variant="ghost" size="s" disabled={busy} onClick={onReplace}>
            Thay video
          </Button>
        </FileRow>
        {kept ? (
          <p className="text-[13px] leading-5 text-muted-foreground">
            Video mới chờ lần xuất bản tới. Người học vẫn xem “
            {kept.originalFilename ?? 'video hiện tại'}”.
          </p>
        ) : null}
      </Card>
      {asset.status === 'PROCESSING' ? <Processing pct={asset.processingPct} /> : null}
      {asset.status === 'FAILED' ? (
        <Alert variant="warning">
          <CircleAlert />
          <AlertDescription className="text-[13px] leading-5">
            {FAILURES[asset.failureCode ?? ''] ?? FAILURES.PROCESSING_FAILED}
          </AlertDescription>
        </Alert>
      ) : null}
      {asset.status === 'READY' && asset.url && asset.durationMs ? (
        <VideoPlayer
          src={asset.url}
          durationMs={asset.durationMs}
          startMs={0}
          reachMs={asset.durationMs}
          canSeekAhead
          onPlayed={() => {}}
          onStop={() => {}}
          onReload={() => refetch()}
        />
      ) : null}
    </>
  )
}

/** "Tiến trình xử lý", with the two steps there are so far. */
function Processing({ pct }: { pct: number }) {
  return (
    <Card>
      <p className="text-sm leading-[21px] font-semibold">Tiến trình xử lý</p>
      <div className="flex items-center gap-2.5">
        <Check aria-hidden className="size-4 shrink-0 text-success" />
        <div className="text-sm leading-[21px]">
          <p>Tải lên</p>
          <p className="text-[13px] leading-5 text-muted-foreground">Hoàn tất</p>
        </div>
      </div>
      <div className="flex items-center gap-2.5">
        <span aria-hidden className="flex size-4 shrink-0 items-center justify-center">
          <span className="size-2.5 rounded-full bg-warning" />
        </span>
        <div className="text-sm leading-[21px]">
          <p>Chuyển mã video</p>
          <p className="text-[13px] leading-5 text-muted-foreground">
            {pct > 0 ? 'Đang chạy' : 'Đang chờ xử lý'} · bạn có thể rời trang, video vẫn được xử lý
          </p>
        </div>
      </div>
      <ProgressBar label="Chuyển mã video" pct={pct} tone="warning" />
    </Card>
  )
}

function DropDraft({
  lesson,
  disabled,
  onDropped,
}: {
  lesson: AuthoringLesson
  disabled: boolean
  onDropped: (lesson: AuthoringLesson) => void
}) {
  const [open, setOpen] = useState(false)
  const drop = useSetVideo(lesson)
  return (
    <>
      <Button
        type="button"
        variant="ghost"
        size="s"
        disabled={disabled}
        onClick={() => {
          drop.reset()
          setOpen(true)
        }}
      >
        Bỏ video mới
      </Button>
      <AlertDialog open={open} onOpenChange={(next) => !drop.isPending && setOpen(next)}>
        <AlertDialogContent>
          <AlertDialogTitle>Bỏ video mới?</AlertDialogTitle>
          <AlertDialogDescription>
            Bài trở lại với “{lesson.publishedVideo?.originalFilename ?? 'video trước đó'}”. Muốn
            dùng video mới thì phải tải lên lại.
          </AlertDialogDescription>
          {drop.error ? (
            <p role="alert" className="text-[13px] leading-5 text-destructive">
              {errorMessage(drop.error)}
            </p>
          ) : null}
          <AlertDialogFooter>
            <Button
              type="button"
              variant="outline"
              size="m"
              className="border-input bg-surface"
              disabled={drop.isPending}
              onClick={() => setOpen(false)}
            >
              Giữ lại
            </Button>
            <Button
              type="button"
              size="m"
              disabled={drop.isPending}
              onClick={() => drop.mutate(null, { onSuccess: onDropped })}
            >
              {drop.isPending ? 'Đang bỏ…' : 'Bỏ video mới'}
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  )
}
