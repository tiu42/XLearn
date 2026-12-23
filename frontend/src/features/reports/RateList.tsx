import type { ReactNode } from 'react'

import { ProgressBar } from '@/components/app/course/ProgressBar'

/** Green from 80 %, amber below; the bar never claims 100 % while something is left. */
function toneOf(pct: number): 'success' | 'warning' {
  return pct >= 80 ? 'success' : 'warning'
}

/** A card of labelled bars (Figma "Hoàn thành theo bài", "Tỉ lệ đúng theo topic"). */
export function RateCard({
  title,
  description,
  empty,
  rows,
}: {
  title: string
  description?: string
  empty: string
  rows: { key: string; label: ReactNode; pct: number; hint?: string }[]
}) {
  return (
    <section className="flex flex-col gap-3 rounded-2xl border bg-card p-5">
      <div>
        <h2 className="text-base leading-6 font-semibold">{title}</h2>
        {description ? (
          <p className="mt-0.5 text-[13px] leading-5 text-muted-foreground">{description}</p>
        ) : null}
      </div>
      {rows.length === 0 ? (
        <p className="py-6 text-center text-sm text-muted-foreground">{empty}</p>
      ) : (
        <ul className="flex flex-col gap-2.5">
          {rows.map((row) => (
            <li key={row.key} className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] gap-3">
              <span className="text-sm leading-5" title={row.hint}>
                {row.label}
              </span>
              <ProgressBar label={String(row.label)} pct={row.pct} tone={toneOf(row.pct)} />
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
