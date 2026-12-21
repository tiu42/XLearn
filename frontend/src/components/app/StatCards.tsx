export type StatCard = {
  label: string
  /** Undefined while loading. */
  value: number | string | undefined
  caption: string
}

/** Figures above a list (Figma 346:18519, 339:15859). */
export function StatCards({ cards }: { cards: StatCard[] }) {
  return (
    <dl className="mb-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {cards.map((card) => (
        <div key={card.label} className="flex flex-col gap-1 rounded-2xl border bg-card p-4">
          <dt className="text-[13px] leading-5 text-muted-foreground">{card.label}</dt>
          <dd className="text-[26px] leading-[34px] font-bold">{card.value ?? '…'}</dd>
          <dd className="min-h-[18px] text-xs leading-[18px] font-medium text-muted-foreground">
            {card.value === undefined ? null : card.caption}
          </dd>
        </div>
      ))}
    </dl>
  )
}
