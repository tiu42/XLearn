import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { Shield, ShieldCheck } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { Pagination } from '@/components/app/Pagination'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { SearchBox, Toolbar } from '@/components/app/course/Toolbar'
import { Button } from '@/components/ui/button'
import { useCursorPager } from '@/lib/use-cursor-pager'

import { myCertificatesQuery } from './api'
import { CertificateItems, CertificateItemsSkeleton } from './CertificateItems'
import { STATE_LABEL } from './format'
import type { CertificatesSearch } from './search'

/** Three rows of four cards. */
const PAGE_SIZE = 12

// Only the expiry date decides the state (21/12/2026): expiring = within 30 days.
const TABS = [
  { state: undefined, label: 'Tất cả', count: 'all' },
  { state: 'ACTIVE', label: STATE_LABEL.ACTIVE, count: 'active' },
  { state: 'EXPIRING', label: STATE_LABEL.EXPIRING, count: 'expiring' },
  { state: 'EXPIRED', label: STATE_LABEL.EXPIRED, count: 'expired' },
] as const

type CertificateListPageProps = {
  search: CertificatesSearch
  onSearchChange: (patch: Partial<CertificatesSearch>) => void
  /** The learner's name, printed on the certificates. */
  holder: string
}

/**
 * SCR-L13 Chứng chỉ (UC-13). Figma 318:18797, 318:18845 and 365:23114 (empty). No "Bộ lọc"
 * button, as on the exam list. "Xác minh chứng chỉ" (UC-14 3a) is reached from here, since
 * the sidebar has no item for it.
 */
export function CertificateListPage({ search, onSearchChange, holder }: CertificateListPageProps) {
  const pager = useCursorPager(JSON.stringify(search))
  const query = useQuery(
    myCertificatesQuery({
      q: search.q,
      state: search.state,
      limit: PAGE_SIZE,
      cursor: pager.cursor,
    }),
  )
  const header = (
    <div className="flex flex-wrap items-start justify-between gap-x-4">
      <PageHeader
        title="Chứng chỉ"
        description="Chứng chỉ bạn đã nhận từ khóa học và kỳ thi, kèm thời hạn hiệu lực."
      />
      <Button asChild variant="outline" size="m" className="mb-6 bg-surface">
        <Link to="/certificates/verify">
          <ShieldCheck aria-hidden />
          Xác minh chứng chỉ
        </Link>
      </Button>
    </div>
  )

  // No certificate at all (UC-13 2a): Figma shows neither tabs nor search.
  if (!search.q && !query.isPlaceholderData && query.data?.counts.all === 0) {
    return (
      <>
        {header}
        <EmptyState
          icon={<Shield />}
          title="Bạn chưa có chứng chỉ nào"
          description="Hoàn thành các khóa có cấp chứng chỉ để nhận chứng chỉ tại đây."
          action={
            <Button asChild size="m">
              <Link to="/my-courses">Đến Khóa học của tôi</Link>
            </Button>
          }
        />
      </>
    )
  }

  const certificates = query.data?.items
  let results
  if (query.isError && !certificates) {
    results = (
      <EmptyState
        icon={<Shield />}
        title="Không tải được danh sách chứng chỉ"
        description="Kiểm tra kết nối mạng rồi thử lại."
        action={
          <Button size="m" onClick={() => void query.refetch()}>
            Thử lại
          </Button>
        }
      />
    )
  } else if (!certificates) {
    results = <CertificateItemsSkeleton />
  } else if (certificates.length === 0 && pager.page === 1) {
    results = (
      <EmptyState
        icon={<Shield />}
        title="Không tìm thấy chứng chỉ phù hợp"
        description="Thử từ khóa khác hoặc chọn trạng thái khác."
        action={
          <Button
            variant="outline"
            size="m"
            className="bg-surface"
            onClick={() => onSearchChange({ q: undefined, state: undefined })}
          >
            Xóa bộ lọc
          </Button>
        }
      />
    )
  } else {
    const nextCursor = query.data?.page.nextCursor
    results = (
      <>
        <CertificateItems
          certificates={certificates}
          holder={holder}
          stale={query.isPlaceholderData}
        />
        <Pagination
          page={pager.page}
          pageSize={PAGE_SIZE}
          shown={certificates.length}
          totalCount={query.data?.totalCount ?? 0}
          unit="chứng chỉ"
          busy={query.isPlaceholderData}
          onPrevious={pager.page > 1 ? pager.previous : undefined}
          onNext={nextCursor ? () => pager.next(nextCursor) : undefined}
        />
      </>
    )
  }

  return (
    <>
      {header}
      <Toolbar
        left={
          <SegmentedControl
            label="Trạng thái chứng chỉ"
            options={TABS.map((tab) => ({
              value: tab.state,
              label: tab.label,
              content: (
                <>
                  {tab.label}
                  <span className="text-xs font-medium text-muted-foreground">
                    {query.data?.counts[tab.count]}
                  </span>
                </>
              ),
            }))}
            value={search.state}
            onChange={(state) => onSearchChange({ state })}
            itemClassName="gap-2 px-3.5 text-sm font-medium aria-pressed:font-semibold"
          />
        }
      >
        <SearchBox
          value={search.q ?? ''}
          placeholder="Tìm chứng chỉ…"
          onChange={(q) => onSearchChange({ q: q || undefined })}
        />
      </Toolbar>
      {results}
    </>
  )
}
