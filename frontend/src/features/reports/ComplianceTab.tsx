import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { BellRing, ChevronRight } from 'lucide-react'

import { Pagination } from '@/components/app/Pagination'
import { Person } from '@/components/app/Person'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { StatCards } from '@/components/app/StatCards'
import { formatDay, vnDay } from '@/components/app/course/format'
import { ProgressBar } from '@/components/app/course/ProgressBar'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { NotifyDialog } from '@/features/learners/NotifyDialog'
import { cn } from '@/lib/utils'

import { COMPLIANCE_PAGE_SIZE, complianceQuery, type ComplianceReport } from './api'
import { pct } from './format'
import { RateCard } from './RateList'
import type { ComplianceState, ReportSearch } from './search'

const TABS = [
  { value: 'OVERDUE', label: 'Quá hạn', count: 'overdue' },
  { value: 'NOT_COMPLETED', label: 'Chưa hoàn thành', count: 'notCompleted' },
  { value: 'COMPLETED', label: 'Đã hoàn thành', count: 'completed' },
] as const

function cards(stats: ComplianceReport['stats'] | undefined) {
  return [
    {
      label: 'Được chỉ định',
      value: stats?.assigned,
      caption: stats ? `Có hạn: ${stats.withDue} · không hạn: ${stats.withoutDue}` : '',
    },
    {
      label: 'Đã hoàn thành',
      value: stats?.completed,
      caption: stats?.assigned ? pct((stats.completed / stats.assigned) * 100) : '',
    },
    {
      label: 'Chưa hoàn thành, còn hạn',
      value: stats?.onTrack,
      caption: stats?.nearestDue ? `Hạn gần nhất ${formatDay(stats.nearestDue)}` : '',
    },
    {
      label: 'Quá hạn',
      value: stats?.overdue,
      caption: stats?.assigned
        ? `${pct((stats.overdue / stats.assigned) * 100)} người được chỉ định`
        : '',
    },
  ]
}

const CELL = 'px-5 py-3 align-middle'

/** UC-21 2a, Figma 351:19651: assigned learners only. */
export function ComplianceTab({
  courseId,
  search,
  published,
  onSearchChange,
}: {
  courseId: string
  search: ReportSearch
  published: boolean
  onSearchChange: (patch: Partial<ReportSearch>) => void
}) {
  const query = useQuery(complianceQuery(courseId, search))
  const report = query.data
  const state: ComplianceState = search.state ?? 'OVERDUE'
  const page = search.page ?? 1
  const [reminding, setReminding] = useState(false)

  if (query.isError && !report) {
    return (
      <Alert variant="destructive">
        <AlertDescription className="flex items-center gap-3">
          Không tải được báo cáo.
          <Button size="s" variant="outline" onClick={() => void query.refetch()}>
            Thử lại
          </Button>
        </AlertDescription>
      </Alert>
    )
  }
  return (
    <div className={cn('flex flex-col gap-5', query.isPlaceholderData && 'opacity-60')}>
      <StatCards cards={cards(report?.stats)} />
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
        <RateCard
          title="Hoàn thành theo phòng ban"
          empty="Chưa có người được chỉ định."
          rows={(report?.departments ?? []).map((d) => ({
            key: d.departmentId ?? 'none',
            label: d.name ?? 'Chưa có phòng ban',
            pct: d.completedPct,
            hint: `${d.assigned} người được chỉ định`,
          }))}
        />
        <section className="overflow-hidden rounded-2xl border bg-card">
          <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
            <SegmentedControl
              label="Nhóm người học"
              options={TABS.map((tab) => ({
                value: tab.value,
                label: tab.label,
                content: (
                  <>
                    {tab.label}
                    <span className="text-xs font-medium text-muted-foreground">
                      {report?.counts[tab.count]}
                    </span>
                  </>
                ),
              }))}
              value={state}
              onChange={(next) => onSearchChange({ state: next, page: undefined })}
              itemClassName="gap-2 px-3 text-sm font-medium aria-pressed:font-semibold"
            />
            {state === 'COMPLETED' ? null : (
              <Button
                variant="outline"
                size="m"
                className="bg-surface"
                disabled={!published || !report?.counts[state === 'OVERDUE' ? 'overdue' : 'notCompleted']}
                onClick={() => setReminding(true)}
              >
                <BellRing aria-hidden />
                Gửi nhắc nhở
              </Button>
            )}
          </div>
          <Rows courseId={courseId} state={state} items={report?.items} />
          {report && report.totalCount > COMPLIANCE_PAGE_SIZE ? (
            <div className="px-5 pb-4 [&>nav]:mt-0">
              <Pagination
                page={page}
                pageSize={COMPLIANCE_PAGE_SIZE}
                shown={report.items.length}
                totalCount={report.totalCount}
                unit="người"
                busy={query.isPlaceholderData}
                onPrevious={page > 1 ? () => onSearchChange({ page: page - 1 > 1 ? page - 1 : undefined }) : undefined}
                onNext={
                  page * COMPLIANCE_PAGE_SIZE < report.totalCount
                    ? () => onSearchChange({ page: page + 1 })
                    : undefined
                }
              />
            </div>
          ) : null}
        </section>
      </div>
      {reminding ? (
        <NotifyDialog
          courseId={courseId}
          title="Gửi nhắc nhở"
          audience={state === 'OVERDUE' ? 'OVERDUE' : 'NOT_COMPLETED'}
          onClose={() => setReminding(false)}
        />
      ) : null}
    </div>
  )
}

function Rows({
  courseId,
  state,
  items,
}: {
  courseId: string
  state: ComplianceState
  items: ComplianceReport['items'] | undefined
}) {
  if (!items) return <div className="h-60 animate-pulse bg-subtle" aria-hidden />
  if (items.length === 0) {
    return (
      <p className="border-t px-5 py-10 text-center text-sm text-muted-foreground">
        {state === 'OVERDUE' ? 'Không ai quá hạn.' : 'Không có ai trong nhóm này.'}
      </p>
    )
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[600px] text-sm">
        <thead className="bg-subtle text-left text-[13px] text-muted-foreground">
          <tr>
            <th className={cn(CELL, 'py-2.5 font-medium')}>Người học</th>
            <th className={cn(CELL, 'py-2.5 font-medium')}>Hạn</th>
            <th className={cn(CELL, 'py-2.5 font-medium')}>
              {state === 'COMPLETED' ? 'Hoàn thành' : 'Quá hạn'}
            </th>
            <th className={cn(CELL, 'w-48 py-2.5 font-medium')}>Tiến độ</th>
            <th className={CELL}>
              <span className="sr-only">Chi tiết</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((row) => (
            <tr key={row.enrollmentId} className="border-t hover:bg-subtle/60">
              <td className={cn(CELL, 'max-w-0')}>
                <Person name={row.fullName}>{row.departmentName ?? row.email}</Person>
              </td>
              <td className={CELL}>{row.dueDate ? formatDay(row.dueDate, true) : '—'}</td>
              <td className={CELL}>
                {state === 'COMPLETED' ? (
                  row.completedAt ? (
                    formatDay(vnDay(row.completedAt), true)
                  ) : (
                    '—'
                  )
                ) : row.overdueDays ? (
                  <span className="font-semibold text-primary-700">{row.overdueDays} ngày</span>
                ) : (
                  '—'
                )}
              </td>
              <td className={CELL}>
                <ProgressBar
                  label={`Tiến độ của ${row.fullName}`}
                  pct={row.progressPct}
                  tone={state === 'COMPLETED' ? 'success' : 'warning'}
                />
              </td>
              <td className={cn(CELL, 'text-right')}>
                <Button asChild variant="ghost" size="icon-sm">
                  <Link
                    to="/teach/courses/$courseId/report/learners/$userId"
                    params={{ courseId, userId: row.userId }}
                    aria-label={`Xem chi tiết ${row.fullName}`}
                  >
                    <ChevronRight aria-hidden />
                  </Link>
                </Button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
