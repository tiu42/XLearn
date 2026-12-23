import { AttachmentList, type Attachment } from '@/features/attachments/AttachmentList'

/** The "Tài liệu" tab and the side card of Figma 318:17999. */
export function CourseAttachments({
  items,
  compact = false,
}: {
  items: Attachment[]
  compact?: boolean
}) {
  const locked = items.some((item) => !item.url)
  return (
    <section className="flex flex-col gap-2 rounded-2xl border bg-card p-5">
      <h2 className="text-base leading-6 font-semibold">
        Tài liệu đính kèm
        <span className="font-normal text-muted-foreground"> · {items.length} tệp</span>
      </h2>
      {locked && !compact ? (
        <p className="text-[13px] leading-5 text-muted-foreground">
          Tham gia khóa học để tải tài liệu.
        </p>
      ) : null}
      <AttachmentList items={compact ? items.slice(0, 5) : items} className="-mx-2" />
    </section>
  )
}
