export default function Loading() {
  return (
    <div className="space-y-4 animate-pulse">
      <div className="flex items-center justify-between">
        <div className="h-8 w-32 bg-[var(--muted)] rounded" />
        <div className="h-8 w-24 bg-[var(--muted)] rounded" />
      </div>
      <div className="h-10 bg-[var(--muted)] rounded" />
      <div className="h-12 bg-[var(--card)] rounded-xl border border-[var(--border)]" />
      {Array.from({ length: 8 }).map((_, i) => (
        <div key={i} className="h-14 bg-[var(--card)] rounded-xl border border-[var(--border)]" />
      ))}
    </div>
  );
}
