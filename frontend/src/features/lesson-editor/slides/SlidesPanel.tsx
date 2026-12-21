import { useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { CircleAlert, Presentation } from 'lucide-react'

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
import { SlideViewer } from '@/features/slides/SlideViewer'
import { errorMessage } from '@/lib/problem'
import { cn } from '@/lib/utils'

import type { AuthoringLesson } from '../api'
import { Card, DropZone, FileRow, Uploading } from '../upload/parts'
import { sizeLabel } from '../upload/size'
import type { Upload } from '../upload/useUpload'
import { slidesQuery, useSetSlides, type LessonSlides, type SlideDeck } from './api'
import { ACCEPT } from './useSlideUpload'

const FAILURES: Record<string, string> = {
  UNREADABLE: 'Không đọc được tệp này: tệp hỏng hoặc không đúng định dạng. Hãy tải lên tệp khác.',
  PASSWORD_PROTECTED: 'Tệp có mật khẩu. Bỏ mật khẩu rồi tải lên lại.',
  EMPTY: 'Tệp không có trang nào để hiển thị.',
  TOO_MANY_PAGES: 'Tệp có hơn 300 trang. Hãy chia nhỏ thành nhiều bài.',
  CONVERTER_MISSING:
    'Máy chủ chưa chuyển được PPTX. Hãy xuất bài trình chiếu thành PDF rồi tải bản PDF lên.',
  PROCESSING_FAILED: 'Không xử lý được tệp này. Hãy thử lại hoặc tải bản PDF lên.',
}

/** The slides of a lesson (UC-16 2d; Figma 336:15577, without the AI). */
export function SlidesPanel({ lesson, upload }: { lesson: AuthoringLesson; upload: Upload }) {
  const inputRef = useRef<HTMLInputElement>(null)
  const query = useQuery(slidesQuery(lesson.id))
  const { running, problem } = upload
  const pick = () => inputRef.current?.click()
  const deck = query.data?.deck
  useTellWhenProcessed(lesson.courseId, deck)

  return (
    <div className="flex flex-col gap-4">
      <input
        ref={inputRef}
        type="file"
        accept={ACCEPT}
        aria-label="Tệp trình chiếu"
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
      {running ? (
        <Uploading
          Icon={Presentation}
          label="Tải tệp trình chiếu lên"
          upload={running}
          onCancel={upload.cancel}
        />
      ) : null}
      {query.data && deck ? (
        <CurrentDeck
          key={deck.id}
          lesson={lesson}
          slides={query.data}
          deck={deck}
          busy={running !== null}
          onReplace={pick}
          onReload={() => query.refetch()}
        />
      ) : query.data ? (
        running ? null : (
          <DropZone
            title="Kéo tệp trình chiếu vào đây hoặc chọn tệp"
            hint="PPTX hoặc PDF, tối đa 50 MB. Hiệu ứng, âm thanh và video trong slide sẽ mất."
            button="Chọn tệp"
            onPick={pick}
            onFile={upload.start}
          />
        )
      ) : query.isError ? (
        <div className="flex flex-col items-start gap-2">
          <p role="alert" className="text-[13px] leading-5 text-destructive">
            {errorMessage(query.error)}
          </p>
          <Button type="button" variant="outline" size="s" onClick={() => void query.refetch()}>
            Thử lại
          </Button>
        </div>
      ) : (
        <p role="status" className="text-[13px] leading-5 text-muted-foreground">
          Đang tải slide…
        </p>
      )}
    </div>
  )
}

/** The outline and the preview show the state of the file too. */
function useTellWhenProcessed(courseId: string, deck: SlideDeck | null | undefined) {
  const queryClient = useQueryClient()
  const status = deck?.source?.status
  const last = useRef(status)
  useEffect(() => {
    if (last.current === 'PROCESSING' && status && status !== 'PROCESSING') {
      void queryClient.invalidateQueries({ queryKey: outlineQuery(courseId).queryKey })
      refreshContent(queryClient)
    }
    last.current = status
  }, [status, courseId, queryClient])
}

function CurrentDeck({
  lesson,
  slides: { published },
  deck,
  busy,
  onReplace,
  onReload,
}: {
  lesson: AuthoringLesson
  slides: LessonSlides
  deck: SlideDeck
  busy: boolean
  onReplace: () => void
  onReload: () => Promise<unknown>
}) {
  const { source, slides } = deck
  const isDraft = deck.status === 'DRAFT'
  const failure = source?.status === 'FAILED' ? (source.failureCode ?? '') : null
  return (
    <>
      <Card>
        <FileRow
          Icon={Presentation}
          name={source?.originalFilename ?? 'Bộ slide của bài'}
          detail={[
            source && sizeLabel(source.sizeBytes),
            slides.length > 0 && `${slides.length} trang`,
            `phiên bản ${deck.version}`,
            source && `tải lên ${updatedLabel(source.createdAt)}`,
          ]
            .filter(Boolean)
            .join(' · ')}
        >
          {isDraft && source ? (
            <DropDraft lesson={lesson} hasPublished={published !== null} disabled={busy} />
          ) : null}
          <Button type="button" variant="ghost" size="s" disabled={busy} onClick={onReplace}>
            Thay tệp
          </Button>
        </FileRow>
        <p className="text-[13px] leading-5 text-muted-foreground">
          {isDraft && published && lesson.status === 'PUBLISHED'
            ? `Bộ slide mới chờ lần xuất bản tới. Người học vẫn xem phiên bản ${published.version} (${published.slideCount} trang).`
            : 'Hỗ trợ PPTX, PDF, tối đa 50 MB. Muốn sửa nội dung trang thì sửa ở tệp gốc rồi thay tệp.'}
        </p>
      </Card>
      {source?.status === 'PROCESSING' ? (
        <Card>
          <p className="text-sm leading-[21px] font-semibold">Đang chuyển từng trang thành ảnh</p>
          <p className="text-[13px] leading-5 text-muted-foreground">
            {source.processingPct > 0 ? 'Đang chạy' : 'Đang chờ xử lý'} · bạn có thể rời trang, tệp
            vẫn được xử lý
          </p>
          <ProgressBar label="Chuyển trang thành ảnh" pct={source.processingPct} tone="warning" />
        </Card>
      ) : null}
      {failure !== null ? (
        <Alert variant="warning">
          <CircleAlert />
          <AlertDescription className="text-[13px] leading-5">
            {FAILURES[failure] ?? FAILURES.PROCESSING_FAILED}
          </AlertDescription>
        </Alert>
      ) : null}
      {slides.length > 0 ? <Pages slides={slides} onReload={onReload} /> : null}
    </>
  )
}

/** One page large with its notes, and all of them to choose from. */
function Pages({
  slides,
  onReload,
}: {
  slides: SlideDeck['slides']
  onReload: () => Promise<unknown>
}) {
  const [slideNo, setSlideNo] = useState(1)
  const shown = slides[slideNo - 1]
  return (
    <>
      <SlideViewer
        slides={slides.map((slide) => ({ ...slide, title: null }))}
        slideNo={slideNo}
        onSlideChange={setSlideNo}
        onReload={onReload}
      />
      <section aria-label="Ghi chú thuyết minh" className="rounded-xl bg-subtle px-3.5 py-3">
        <h3 className="text-sm leading-[21px] font-semibold">Ghi chú thuyết minh</h3>
        <p className="text-[13px] leading-5 text-muted-foreground">
          Chỉ giảng viên xem được, người học không thấy.
        </p>
        <p className="mt-2 text-sm leading-[21px] wrap-anywhere whitespace-pre-line">
          {shown.speakerNotes ?? (
            <span className="text-muted-foreground">Trang {slideNo} không có ghi chú.</span>
          )}
        </p>
      </section>
      <h3 className="text-sm leading-[21px] font-semibold">{slides.length} trang</h3>
      <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3">
        {slides.map((slide) => (
          <li key={slide.position}>
            <button
              type="button"
              aria-current={slide.position === slideNo || undefined}
              aria-label={`Xem trang ${slide.position}`}
              className="w-full rounded-lg text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
              onClick={() => setSlideNo(slide.position)}
            >
              <img
                src={slide.imageUrl}
                alt=""
                loading="lazy"
                className={cn(
                  'aspect-video w-full rounded-lg border bg-white object-contain',
                  slide.position === slideNo && 'border-primary ring-1 ring-primary',
                )}
              />
              <span className="mt-1.5 block text-[13px] leading-5 text-muted-foreground">
                Trang {slide.position}
                {slide.speakerNotes ? ' · có ghi chú' : ''}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </>
  )
}

function DropDraft({
  lesson,
  hasPublished,
  disabled,
}: {
  lesson: AuthoringLesson
  hasPublished: boolean
  disabled: boolean
}) {
  const [open, setOpen] = useState(false)
  const drop = useSetSlides(lesson)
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
        Bỏ tệp mới
      </Button>
      <AlertDialog open={open} onOpenChange={(next) => !drop.isPending && setOpen(next)}>
        <AlertDialogContent>
          <AlertDialogTitle>Bỏ tệp mới?</AlertDialogTitle>
          <AlertDialogDescription>
            {hasPublished
              ? 'Bài trở lại với bộ slide người học đang xem.'
              : 'Bài sẽ chưa có slide nào.'}{' '}
            Muốn dùng tệp này thì phải tải lên lại.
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
              onClick={() => drop.mutate(null)}
            >
              {drop.isPending ? 'Đang bỏ…' : 'Bỏ tệp mới'}
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  )
}
