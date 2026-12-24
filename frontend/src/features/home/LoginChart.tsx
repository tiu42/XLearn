import { formatDay } from '@/components/app/course/format'
import { cn } from '@/lib/utils'

import type { AdminOverview } from './api'
import { axisTop } from './format'

/** People who signed in per day. One series, so no legend; the figures are in the tooltip and,
 * for screen readers, in a table. */
export function LoginChart({ days }: { days: AdminOverview['logins'] }) {
  const top = axisTop(Math.max(...days.map((d) => d.users)))
  return (
    <div className="px-5 pb-4">
      <div aria-hidden className="flex gap-3">
        <div className="relative h-40 w-6 shrink-0 text-[11px] leading-none text-muted-foreground tabular-nums">
          {[top, top / 2, 0].map((n, i) => (
            <span
              key={n}
              className="absolute right-0 -translate-y-1/2"
              style={{ top: `${i * 50}%` }}
            >
              {n}
            </span>
          ))}
        </div>
        <div className="min-w-0 flex-1">
          <div className="relative flex h-40 border-b">
            <span className="absolute inset-x-0 top-0 border-t border-border/70" />
            <span className="absolute inset-x-0 top-1/2 border-t border-border/70" />
            {days.map((d, i) => (
              // The whole column answers to the pointer, not only the bar.
              <div key={d.day} className="group relative flex min-w-0 flex-1 items-end justify-center px-px">
                <div
                  className="w-full max-w-6 rounded-t-[4px] bg-[#4c8fd6] group-hover:bg-[#3a78ba]"
                  style={{ height: `${(d.users / top) * 100}%`, minHeight: d.users ? 2 : 0 }}
                />
                <div
                  className={cn(
                    'pointer-events-none absolute top-1 z-10 hidden rounded-lg border bg-popover px-3 py-2 text-[13px] leading-5 whitespace-nowrap shadow-md group-hover:block',
                    i < days.length / 2 ? 'left-full' : 'right-full',
                  )}
                >
                  <p className="font-semibold">{formatDay(d.day)}</p>
                  <p>{d.users} người đăng nhập</p>
                  <p className="text-muted-foreground">{d.failed} lần bị từ chối</p>
                </div>
              </div>
            ))}
          </div>
          <div className="mt-1.5 flex text-[11px] leading-4 text-muted-foreground tabular-nums">
            {days.map((d, i) => (
              <span
                key={d.day}
                // Fewer days on a narrow screen; today always.
                className={cn(
                  'flex min-w-0 flex-1 justify-center whitespace-nowrap',
                  (days.length - 1 - i) % 4 && 'max-md:invisible',
                )}
              >
                {formatDay(d.day, false)}
              </span>
            ))}
          </div>
        </div>
      </div>
      {/* On a div: a table does not shrink to the 1 px of sr-only and would widen the page. */}
      <div className="sr-only">
        <table>
          <caption>Đăng nhập theo ngày</caption>
          <thead>
            <tr>
              <th>Ngày</th>
              <th>Người đăng nhập</th>
              <th>Lần bị từ chối</th>
            </tr>
          </thead>
          <tbody>
            {days.map((d) => (
              <tr key={d.day}>
                <td>{formatDay(d.day)}</td>
                <td>{d.users}</td>
                <td>{d.failed}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
