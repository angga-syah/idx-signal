export default function Loading() {
  return (
    <div className="space-y-4 animate-pulse">
      <div className="h-8 w-48 bg-[var(--muted)] rounded" />
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="h-24 bg-[var(--card)] rounded-xl border border-[var(--border)]" />
        ))}
      </div>
      <div className="h-64 bg-[var(--card)] rounded-xl border border-[var(--border)]" />
      <div className="h-48 bg-[var(--card)] rounded-xl border border-[var(--border)]" />
    </div>
  );
}
