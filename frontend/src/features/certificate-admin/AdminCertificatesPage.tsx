import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'

import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { Pagination } from '@/components/app/Pagination'
import { Person } from '@/components/app/Person'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { StatCards } from '@/components/app/StatCards'
import { SearchBox } from '@/components/app/course/Toolbar'
import { Button } from '@/components/ui/button'
import { formatDate, groupCode } from '@/features/certificates/format'
import { useCursorPager } from '@/lib/use-cursor-pager'
import { cn } from '@/lib/utils'

import {
  ADMIN_CERTIFICATES_PAGE_SIZE,
  adminCertificatesQuery,
  type AdminCertificateRow,
  type AdminCertificateState,
} from './api'
import { CertificateActions } from './CertificateActions'
import { CertificateStatePill } from './CertificateStatePill'
import type { AdminCertificatesSearch } from './search'

const HEAD = 'px-3 py-2.5 text-left text-xs font-medium text-muted-foreground first:pl-5 last:pr-5'
const CELL = 'px-3 py-3 align-middle text-sm leading-[21px] first:pl-5 last:pr-5'

const TABS: { state: AdminCertificateState | undefined; label: string; count: Count }[] = [
  { state: undefined, label: 'Tất cả', count: 'all' },
  { state: 'ACTIVE', label: 'Còn hiệu lực', count: 'active' },
  { state: 'EXPIRING', label: 'Sắp hết hạn', count: 'expiring' },
  { state: 'EXPIRED', label: 'Đã hết hạn', count: 'expired' },
  { state: 'REVOKED', label: 'Đã thu hồi', count: 'revoked' },
]
type Count = 'all' | 'active' | 'expiring' | 'expired' | 'revoked'

type Props = {
  search: AdminCertificatesSearch
  onSearchChange: (patch: Partial<AdminCertificatesSearch>) => void
}

/** Every certificate for the admin: anyone's, revoked ones too; renew or revoke. */
export function AdminCertificatesPage({ search, onSearchChange }: Props) {
  const pager = useCursorPager(JSON.stringify(search))
  const query = useQuery(
    adminCertificatesQuery({
      q: search.q,
      state: search.state,
      cursor: pager.cursor,
      limit: ADMIN_CERTIFICATES_PAGE_SIZE,
    }),
  )
  const items = query.data?.items
  const counts = query.data?.counts

  let results
  if (query.isError && !items) {
    results = (
      <div className="border-t p-5">
        <EmptyState
          title="Không tải được danh sách chứng chỉ"
          description="Kiểm tra kết nối mạng rồi thử lại."
          action={
            <Button size="m" onClick={() => void query.refetch()}>
              Thử lại
            </Button>
          }
        />
      </div>
    )
  } else if (!items) {
    results = <p className="border-t px-5 py-10 text-center text-sm text-muted-foreground">Đang tải…</p>
  } else if (items.length === 0 && pager.page === 1) {
    results = (
      <div className="border-t p-5">
        <EmptyState
          title={search.q || search.state ? 'Không có chứng chỉ phù hợp' : 'Chưa có chứng chỉ'}
          description={
            search.q || search.state
              ? 'Thử từ khóa khác hoặc chọn trạng thái khác.'
              : 'Chứng chỉ được cấp tự động khi người học hoàn thành khóa hoặc đạt kỳ thi.'
          }
        />
      </div>
    )
  } else {
    const nextCursor = query.data?.page.nextCursor
    results = (
      <>
        <div className="overflow-x-auto">
          <table
            aria-busy={query.isPlaceholderData}
            className={cn('w-full min-w-[960px]', query.isPlaceholderData && 'opacity-60')}
          >
            <thead className="bg-subtle">
              <tr>
                <th className={HEAD}>Người nhận</th>
                <th className={HEAD}>Chứng chỉ</th>
                <th className={cn(HEAD, 'w-[120px]')}>Ngày cấp</th>
                <th className={cn(HEAD, 'w-[120px]')}>Hết hạn</th>
                <th className={cn(HEAD, 'w-[140px]')}>Trạng thái</th>
                <th className={cn(HEAD, 'w-[64px]')}>
                  <span className="sr-only">Thao tác</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {items.map((row) => (
                <Row key={row.id} row={row} />
              ))}
            </tbody>
          </table>
        </div>
        <div className="border-t px-5 pb-4 [&>nav]:mt-0 [&>nav]:border-t-0">
          <Pagination
            page={pager.page}
            pageSize={ADMIN_CERTIFICATES_PAGE_SIZE}
            shown={items.length}
            totalCount={query.data?.totalCount ?? 0}
            unit="chứng chỉ"
            busy={query.isPlaceholderData}
            onPrevious={pager.page > 1 ? pager.previous : undefined}
            onNext={nextCursor ? () => pager.next(nextCursor) : undefined}
          />
        </div>
      </>
    )
  }

  return (
    <>
      <PageHeader
        title="Chứng chỉ"
        description="Mọi chứng chỉ đã cấp, kể cả đã thu hồi. Gia hạn hoặc thu hồi khi cần."
      />
      <StatCards
        cards={[
          { label: 'Đã cấp', value: counts?.all, caption: 'Khớp từ khóa tìm' },
          { label: 'Còn hiệu lực', value: counts?.active, caption: 'Hơn 30 ngày nữa mới hết hạn' },
          { label: 'Sắp hết hạn', value: counts?.expiring, caption: 'Trong 30 ngày tới' },
          { label: 'Đã thu hồi', value: counts?.revoked, caption: 'Không còn giá trị' },
        ]}
      />
      <section aria-label="Danh sách chứng chỉ" className="overflow-hidden rounded-2xl border bg-card">
        <div className="flex flex-wrap items-center gap-3 px-5 py-4">
          <SearchBox
            value={search.q ?? ''}
            placeholder="Tìm người nhận, email, tên hoặc mã chứng chỉ…"
            className="sm:w-[340px]"
            onChange={(q) => onSearchChange({ q: q || undefined })}
          />
          <SegmentedControl
            label="Trạng thái chứng chỉ"
            options={TABS.map((tab) => ({
              value: tab.state ?? 'ALL',
              label: tab.label,
              content: (
                <>
                  {tab.label}
                  <span className="text-xs font-medium text-muted-foreground">
                    {counts?.[tab.count]}
                  </span>
                </>
              ),
            }))}
            value={search.state ?? 'ALL'}
            onChange={(value) =>
              onSearchChange({
                state: value === 'ALL' ? undefined : (value as AdminCertificateState),
              })
            }
          />
        </div>
        {results}
      </section>
    </>
  )
}

function Row({ row }: { row: AdminCertificateRow }) {
  return (
    <tr className="border-t hover:bg-subtle/60">
      <td className={cn(CELL, 'max-w-0')}>
        <Person name={row.holderName}>{row.email}</Person>
      </td>
      <td className={cn(CELL, 'max-w-0')}>
        <Link
          to="/certificates/$certificateId"
          params={{ certificateId: row.id }}
          className="block truncate font-medium hover:underline"
        >
          {row.title}
        </Link>
        <span className="block text-[13px] text-muted-foreground">
          {row.source === 'EXAM' ? 'Kỳ thi' : 'Khóa học'} · {groupCode(row.verificationCode)}
        </span>
        {row.revokedReason ? (
          <span className="block truncate text-[13px] text-muted-foreground">
            Lý do thu hồi: {row.revokedReason}
          </span>
        ) : null}
      </td>
      <td className={CELL}>{formatDate(row.issuedAt)}</td>
      <td className={CELL}>{row.expiresAt ? formatDate(row.expiresAt) : 'Không thời hạn'}</td>
      <td className={CELL}>
        <CertificateStatePill state={row.state} />
      </td>
      <td className={cn(CELL, 'text-right')}>
        {row.state === 'REVOKED' ? null : (
          <CertificateActions
            certificate={{
              id: row.id,
              title: row.title,
              holderName: row.holderName,
              expiresAt: row.expiresAt,
            }}
          />
        )}
      </td>
    </tr>
  )
}
