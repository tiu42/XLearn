import { useState } from 'react'
import { useInfiniteQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { ArrowLeft, ArrowRight, Bell, CheckCheck, MailOpen } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { FramePage } from '@/components/app/FramePage'
import { PageHeader } from '@/components/app/PageHeader'
import { ScrollArea } from '@/components/app/ScrollArea'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { errorMessage } from '@/lib/problem'
import { cn } from '@/lib/utils'

import {
  type Notification,
  type NotificationSpace,
  notificationsQuery,
  useMarkAllRead,
  useMarkRead,
} from './api'
import { fullTime, kindOf, shortTime } from './format'

const EMPTY: Record<NotificationSpace, string> = {
  LEARN:
    'Khi bạn được chỉ định khóa học, sắp đến hạn hay nhận chứng chỉ, thông báo sẽ hiện ở đây.',
  TEACH:
    'Khi bạn được mời giảng dạy, hay có yêu cầu duyệt nội dung được gửi, duyệt hoặc từ chối, thông báo sẽ hiện ở đây.',
}

/**
 * Thông báo (Figma 318:15268, selected 377:22173): the list on the left, the one opened on the
 * right; below 1024 px the opened one takes the place of the list. Opening one marks it read.
 * Both frames fill the window and scroll on their own. Only those of the space it is opened in.
 */
export function NotificationsPage({ space }: { space: NotificationSpace }) {
  const query = useInfiniteQuery(notificationsQuery(space))
  const markRead = useMarkRead()
  const markAll = useMarkAllRead(space)
  const [openId, setOpenId] = useState<string | null>(null)

  const items = query.data?.pages.flatMap((page) => page.items) ?? []
  const unread = query.data?.pages[0]?.unreadCount ?? 0
  const opened = items.find((n) => n.id === openId) ?? null

  function open(notification: Notification) {
    setOpenId(notification.id)
    if (!notification.readAt) markRead.mutate(notification.id)
  }

  const header = (
    <div className="flex flex-wrap items-start justify-between gap-x-4">
      <PageHeader
        title="Thông báo"
        description={
          unread > 0 ? `Bạn có ${unread} thông báo chưa đọc` : 'Bạn đã đọc hết thông báo'
        }
      />
      <Button
        variant="outline"
        size="m"
        className="mb-6 bg-surface"
        disabled={unread === 0 || markAll.isPending}
        onClick={() => markAll.mutate()}
      >
        Đánh dấu tất cả đã đọc
        <CheckCheck aria-hidden />
      </Button>
    </div>
  )

  if (query.isError && !query.data) {
    return (
      <>
        {header}
        <EmptyState
          icon={<Bell />}
          title="Không tải được thông báo"
          description="Kiểm tra kết nối mạng rồi thử lại."
          action={
            <Button size="m" onClick={() => void query.refetch()}>
              Thử lại
            </Button>
          }
        />
      </>
    )
  }
  if (query.data && items.length === 0) {
    return (
      <>
        {header}
        <EmptyState
          icon={<Bell />}
          title="Chưa có thông báo nào"
          description={EMPTY[space]}
        />
      </>
    )
  }

  return (
    <FramePage>
      {header}
      {markAll.isError ? (
        <Alert variant="destructive" className="mb-4 shrink-0" onDismiss={() => markAll.reset()}>
          {errorMessage(markAll.error)}
        </Alert>
      ) : null}
      <div className="grid min-h-0 flex-1 grid-rows-[minmax(0,1fr)] gap-4 lg:grid-cols-[minmax(0,400px)_minmax(0,1fr)]">
        <section
          aria-label="Danh sách thông báo"
          className={cn(
            'overflow-hidden rounded-2xl border bg-card',
            opened && 'max-lg:hidden',
          )}
        >
          <ScrollArea className="h-full">
            {query.data ? (
              <ul className="divide-y">
                {items.map((n) => (
                  <li key={n.id}>
                    <Row notification={n} selected={n.id === openId} onOpen={() => open(n)} />
                  </li>
                ))}
              </ul>
            ) : (
              <ListSkeleton />
            )}
            {query.hasNextPage ? (
              <div className="border-t p-3 text-center">
                <Button
                  variant="link"
                  size="s"
                  disabled={query.isFetchingNextPage}
                  onClick={() => void query.fetchNextPage()}
                >
                  {query.isFetchingNextPage ? 'Đang tải…' : 'Xem thông báo cũ hơn'}
                </Button>
              </div>
            ) : null}
          </ScrollArea>
        </section>
        <section
          aria-label="Chi tiết thông báo"
          className={cn('overflow-hidden rounded-2xl border bg-card', !opened && 'max-lg:hidden')}
        >
          <ScrollArea key={openId} className="h-full">
            {opened ? (
              <Detail notification={opened} onBack={() => setOpenId(null)} />
            ) : (
              <div className="flex flex-col items-center gap-3 px-6 py-24 text-center">
                <span className="rounded-full bg-brand-subtle p-[18px] [&_svg]:size-7">
                  <MailOpen aria-hidden />
                </span>
                <h2 className="text-lg font-semibold">Chưa chọn thông báo</h2>
                <p className="max-w-[360px] text-sm text-muted-foreground">
                  Chọn một thông báo ở danh sách bên trái để xem chi tiết.
                </p>
              </div>
            )}
          </ScrollArea>
        </section>
      </div>
    </FramePage>
  )
}

function Row({
  notification,
  selected,
  onOpen,
}: {
  notification: Notification
  selected: boolean
  onOpen: () => void
}) {
  const kind = kindOf(notification.type)
  const Icon = kind.icon
  const unread = !notification.readAt
  return (
    <button
      type="button"
      onClick={onOpen}
      aria-current={selected ? 'true' : undefined}
      className={cn(
        'flex w-full items-start gap-3 px-4 py-3.5 text-left outline-none hover:bg-subtle focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset',
        selected && 'bg-brand-subtle hover:bg-brand-subtle',
      )}
    >
      <span className="mt-0.5 flex size-9 shrink-0 items-center justify-center rounded-full bg-subtle [&_svg]:size-[18px]">
        <Icon aria-hidden />
      </span>
      <span className="min-w-0 flex-1">
        <span
          className={cn(
            'line-clamp-2 text-sm leading-5',
            unread ? 'font-semibold' : 'text-text-secondary',
            selected && 'text-primary-700',
          )}
        >
          {notification.title}
        </span>
        <span className="mt-1 block text-xs text-muted-foreground">
          {shortTime(notification.createdAt)}
        </span>
      </span>
      {unread ? (
        <span className="mt-2 size-2 shrink-0 rounded-full bg-primary">
          <span className="sr-only">Chưa đọc</span>
        </span>
      ) : null}
    </button>
  )
}

function Detail({ notification, onBack }: { notification: Notification; onBack: () => void }) {
  const kind = kindOf(notification.type)
  const Icon = kind.icon
  return (
    <article className="flex flex-col gap-4 p-6">
      <Button variant="ghost" size="s" className="self-start lg:hidden" onClick={onBack}>
        <ArrowLeft aria-hidden />
        Tất cả thông báo
      </Button>
      <div className="flex items-center gap-3 text-sm text-muted-foreground">
        <span className="flex size-9 items-center justify-center rounded-full bg-brand-subtle text-primary-700 [&_svg]:size-[18px]">
          <Icon aria-hidden />
        </span>
        <span className="font-medium text-foreground">{kind.label}</span>
        <span aria-hidden>·</span>
        <time dateTime={notification.createdAt}>{fullTime(notification.createdAt)}</time>
      </div>
      <h2 className="text-xl leading-7 font-semibold">{notification.title}</h2>
      {notification.body ? (
        <p className="text-[15px] leading-6 whitespace-pre-line text-text-secondary">
          {notification.body}
        </p>
      ) : null}
      {notification.link ? (
        <Button asChild size="m" className="self-start">
          <Link to={notification.link}>
            {kind.action}
            <ArrowRight aria-hidden />
          </Link>
        </Button>
      ) : null}
    </article>
  )
}

function ListSkeleton() {
  return (
    <div className="divide-y" aria-hidden>
      {Array.from({ length: 5 }, (_, i) => (
        <div key={i} className="flex gap-3 px-4 py-3.5">
          <div className="size-9 animate-pulse rounded-full bg-subtle" />
          <div className="flex-1 space-y-2">
            <div className="h-4 w-4/5 animate-pulse rounded bg-subtle" />
            <div className="h-3 w-1/4 animate-pulse rounded bg-subtle" />
          </div>
        </div>
      ))}
    </div>
  )
}
