import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'

import { EmptyState } from '@/components/app/EmptyState'
import { FramePage, ListFrame, STICKY_HEAD } from '@/components/app/FramePage'
import { PageHeader } from '@/components/app/PageHeader'
import { Pagination } from '@/components/app/Pagination'
import { Person } from '@/components/app/Person'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { TableSkeleton } from '@/components/app/TableSkeleton'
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
  let footer
  if (query.isError && !items) {
    results = (
      <div className="p-5">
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
    results = <TableSkeleton label="Đang tải danh sách chứng chỉ" />
  } else if (items.length === 0 && pager.page === 1) {
    results = (
      <div className="p-5">
        <EmptyState
          title={search.q || search.state ? 'Không có chứng chỉ phù hợp' : 'Chưa có chứng chỉ'}
          description={
            search.q || search.state
              ? 'Thử từ khóa khác hoặc chọn trạng thái khác.'
              : 'Chứng chỉ được cấp tự động khi người học hoàn thành khóa hoặc đạt kỳ thi.'
          }
          action={
            search.q || search.state ? (
              <Button
                variant="outline"
                size="m"
                className="bg-surface"
                onClick={() => onSearchChange({ q: undefined, state: undefined })}
              >
                Xóa bộ lọc
              </Button>
            ) : undefined
          }
        />
      </div>
    )
  } else {
    const nextCursor = query.data?.page.nextCursor
    results = (
      <table
        aria-busy={query.isPlaceholderData}
        className={cn(
          'w-full min-w-[960px]',
          query.isPlaceholderData && 'opacity-60 transition-opacity',
        )}
      >
        <thead className={STICKY_HEAD}>
          <tr>
            <th className={HEAD}>Người nhận</th>
            <th className={HEAD}>Chứng chỉ</th>
            <th className={cn(HEAD, 'w-[120px]')}>Ngày cấp</th>
            <th className={cn(HEAD, 'w-[130px]')}>Hết hạn</th>
            <th className={cn(HEAD, 'w-[140px]')}>Trạng thái</th>
            <th className={cn(HEAD, 'w-[68px]')}>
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
    )
    footer = (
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
    )
  }

  return (
    <FramePage className="min-h-[520px]">
      <PageHeader
        title="Chứng chỉ"
        description="Mọi chứng chỉ đã cấp, kể cả đã thu hồi. Gia hạn hoặc thu hồi khi cần."
      />
      <ListFrame
        label="Danh sách chứng chỉ"
        scrollKey={`${pager.page}:${JSON.stringify(search)}`}
        footer={footer}
        toolbar={
          <>
            <SearchBox
              value={search.q ?? ''}
              placeholder="Tìm người nhận, email, tên hoặc mã…"
              className="sm:w-[340px]"
              onChange={(q) => onSearchChange({ q: q || undefined })}
            />
            <SegmentedControl
              label="Trạng thái chứng chỉ"
              options={TABS.map((tab) => ({
                value: tab.state,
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
              value={search.state}
              onChange={(state) => onSearchChange({ state })}
              itemClassName="gap-2 px-3 text-sm font-medium aria-pressed:font-semibold"
            />
          </>
        }
      >
        {results}
      </ListFrame>
    </FramePage>
  )
}

function Row({ row }: { row: AdminCertificateRow }) {
  return (
    <tr className="border-t transition-colors hover:bg-muted/50">
      <td className={cn(CELL, 'max-w-0')}>
        <Person name={row.holderName}>{row.email}</Person>
      </td>
      <td className={cn(CELL, 'max-w-0')}>
        <Link
          to="/certificates/$certificateId"
          params={{ certificateId: row.id }}
          className="block scroll-mt-14 truncate rounded-sm font-semibold outline-none hover:text-primary-700 focus-visible:ring-3 focus-visible:ring-ring/50"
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
