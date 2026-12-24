/** Rows of a list while it loads; 5.10: nothing at all during the first 300 ms. */
export function TableSkeleton({ label }: { label: string }) {
  return (
    <div
      role="status"
      aria-label={label}
      className="flex animate-in flex-col gap-3 p-5 delay-300 fill-mode-both fade-in-0"
    >
      {Array.from({ length: 5 }, (_, i) => (
        <div key={i} className="h-12 animate-pulse rounded-lg bg-subtle" />
      ))}
    </div>
  )
}
