export default function Loading() {
  return (
    <div className="space-y-4 animate-pulse">
      <div className="flex items-center justify-between">
        <div className="h-8 w-48 bg-[var(--muted)] rounded" />
        <div className="h-8 w-32 bg-[var(--muted)] rounded" />
      </div>
      <div className="h-10 bg-[var(--muted)] rounded" />
      {Array.from({ length: 6 }).map((_, i) => (
        <div key={i} className="h-16 bg-[var(--card)] rounded-xl border border-[var(--border)]" />
      ))}
    </div>
  );
}
