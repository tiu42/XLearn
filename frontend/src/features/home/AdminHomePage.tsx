import type { ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, type LinkProps } from '@tanstack/react-router'
import { ChevronRight, CircleCheck, UserPlus } from 'lucide-react'

import { PageHeader } from '@/components/app/PageHeader'
import { Button } from '@/components/ui/button'
import { loginLabel } from '@/features/admin-users/format'
import { generatedLabel } from '@/features/reports/format'
import { cn } from '@/lib/utils'

import { verbOf } from './activity'
import { adminOverviewQuery, type AdminOverview } from './api'
import { CARD_LINK, CardNote, HomeCard, HomeColumns, HomeError, HomeSkeleton, ROW_LINK } from './HomeParts'
import { LoginChart } from './LoginChart'

/**
 * SCR-A01 Tổng quan hệ thống. Redesigned from Figma 356:20399 around what the system records:
 * no AI budget and no activity log page yet. Nothing about training (4.4).
 */
export function AdminHomePage() {
  const query = useQuery(adminOverviewQuery)
  const page = query.data
  if (!page) {
    return query.isError ? <HomeError onRetry={() => void query.refetch()} /> : <HomeSkeleton />
  }
  const today = page.logins[page.logins.length - 1]
  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-x-4">
        <PageHeader title="Tổng quan hệ thống" description={generatedLabel(page.generatedAt)} />
        <div className="mb-6">
          <Button asChild size="m">
            <Link to="/admin/users/new">
              <UserPlus aria-hidden />
              Thêm người dùng
            </Link>
          </Button>
        </div>
      </div>
      <HomeColumns
        main={
          <>
            <HomeCard
              title="Người đăng nhập trong 14 ngày qua"
              action={
                <span className="shrink-0 text-sm leading-[21px] text-muted-foreground">
                  Hôm nay {today.users} người
                </span>
              }
            >
              <LoginChart days={page.logins} />
            </HomeCard>
            <Activity activity={page.activity} />
          </>
        }
        side={
          <>
            <Attention page={page} />
            <Accounts accounts={page.accounts} />
          </>
        }
      />
    </>
  )
}

function Row({
  link,
  title,
  children,
}: {
  link: Pick<LinkProps, 'to' | 'params' | 'search'>
  title: string
  children?: ReactNode
}) {
  return (
    <li className="border-t">
      <Link {...link} className={cn('flex items-center gap-3 px-5 py-3', ROW_LINK)}>
        <span className="min-w-0 flex-1">
          <span className="block text-sm leading-[21px] font-semibold">{title}</span>
          <span className="block text-[13px] leading-5 text-muted-foreground">{children}</span>
        </span>
        <ChevronRight aria-hidden className="size-4 shrink-0 text-muted-foreground" />
      </Link>
    </li>
  )
}

function Attention({ page }: { page: AdminOverview }) {
  const { accounts, locked } = page
  const quiet =
    !locked.length &&
    !accounts.noDepartment &&
    !accounts.neverSignedIn &&
    page.certificateLayoutSet
  return (
    <HomeCard title="Cần xử lý">
      {quiet ? (
        <p className="flex items-center gap-2.5 border-t px-5 py-6 text-sm leading-[21px] text-text-secondary">
          <CircleCheck aria-hidden className="size-[18px] shrink-0 text-success" />
          Không có gì cần xử lý.
        </p>
      ) : (
        <ul>
          {locked.map((account) => (
            <Row
              key={account.userId}
              link={{ to: '/admin/users/$userId', params: { userId: account.userId } }}
              title={`${account.fullName} đang bị khóa đăng nhập`}
            >
              Sai mật khẩu nhiều lần, tự mở sau {Math.ceil(account.secondsLeft / 60)} phút
            </Row>
          ))}
          {accounts.noDepartment ? (
            <Row
              link={{ to: '/admin/users', search: { missing: 'DEPARTMENT', status: 'ACTIVE' } }}
              title={`${accounts.noDepartment} người chưa có phòng ban`}
            >
              Không nhận được khóa chỉ định theo phòng ban
            </Row>
          ) : null}
          {accounts.neverSignedIn ? (
            <Row
              link={{ to: '/admin/users', search: { missing: 'LOGIN', status: 'ACTIVE' } }}
              title={`${accounts.neverSignedIn} người chưa từng đăng nhập`}
            >
              Có thể chưa nhận được mật khẩu ban đầu
            </Row>
          ) : null}
          {page.certificateLayoutSet ? null : (
            <Row link={{ to: '/admin/certificate-template' }} title="Chưa thiết lập mẫu chứng chỉ">
              Chứng chỉ đang in theo mẫu mặc định của XLearn
            </Row>
          )}
        </ul>
      )}
    </HomeCard>
  )
}

function Accounts({ accounts }: { accounts: AdminOverview['accounts'] }) {
  const lines = [
    { label: 'Chỉ học', n: accounts.learnersOnly, search: { role: 'LEARNER', status: 'ACTIVE' } },
    {
      label: 'Người đào tạo',
      n: accounts.instructors,
      search: { role: 'INSTRUCTOR', status: 'ACTIVE' },
    },
    {
      label: 'Quản lý đào tạo',
      n: accounts.trainingManagers,
      search: { role: 'TRAINING_MANAGER', status: 'ACTIVE' },
    },
    { label: 'Quản trị hệ thống', n: accounts.admins, search: { role: 'ADMIN', status: 'ACTIVE' } },
    { label: 'Đã vô hiệu hóa', n: accounts.disabled, search: { status: 'DISABLED' } },
  ] as const
  return (
    <HomeCard
      title={`${accounts.active.toLocaleString('vi-VN')} tài khoản hoạt động`}
      action={
        <Link to="/admin/users" className={CARD_LINK}>
          Xem tất cả
        </Link>
      }
    >
      <ul className="border-t py-1.5">
        {lines.map((line) => (
          <li key={line.label}>
            <Link
              to="/admin/users"
              search={line.search}
              className={cn(
                'flex items-center justify-between gap-3 px-5 py-2 text-sm leading-[21px]',
                ROW_LINK,
              )}
            >
              <span className="text-text-secondary">{line.label}</span>
              <span className="font-semibold tabular-nums">{line.n.toLocaleString('vi-VN')}</span>
            </Link>
          </li>
        ))}
      </ul>
    </HomeCard>
  )
}

function Activity({ activity }: { activity: AdminOverview['activity'] }) {
  return (
    <HomeCard title="Thay đổi gần đây">
      {activity.length ? (
        <ul>
          {activity.map((entry) => (
            <li
              key={entry.id}
              className="flex flex-col gap-x-4 border-t px-5 py-3 md:flex-row md:items-baseline md:justify-between"
            >
              <p className="min-w-0 flex-1 text-sm leading-[21px] wrap-anywhere">
                <span className="font-semibold">{entry.actorName ?? 'Hệ thống'}</span>{' '}
                {verbOf(entry)} <Subject entry={entry} />
              </p>
              <time
                dateTime={entry.at}
                className="shrink-0 text-[13px] leading-5 text-muted-foreground"
              >
                {loginLabel(entry.at)}
              </time>
            </li>
          ))}
        </ul>
      ) : (
        <CardNote>Chưa có thay đổi nào về tài khoản, tổ chức hay mẫu chứng chỉ.</CardNote>
      )}
    </HomeCard>
  )
}

function Subject({ entry }: { entry: AdminOverview['activity'][number] }) {
  if (!entry.subject) return null
  if (entry.entityType !== 'user' || !entry.entityId) {
    return <span className="font-semibold">{entry.subject}</span>
  }
  return (
    <Link
      to="/admin/users/$userId"
      params={{ userId: entry.entityId }}
      className="rounded-sm font-semibold outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
    >
      {entry.subject}
    </Link>
  )
}
