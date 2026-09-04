"use client";

import { useEffect, useState, useCallback, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { Layers, TrendingUp, Zap, Search, Flame, ExternalLink } from "lucide-react";
import { cn } from "@/lib/utils";
import { api, RadarStock } from "@/lib/api";
import { DateNavigator } from "@/components/ui/date-navigator";

const BUCKET_META: Record<string, { label: string; short: string; color: string; icon: React.ElementType }> = {
  "bs":       { label: "Buy Signal",    short: "BS",   color: "text-emerald-400 bg-emerald-500/15 border-emerald-500/30",  icon: TrendingUp },
  "live":     { label: "Live Signal",   short: "Live", color: "text-yellow-400 bg-yellow-500/15 border-yellow-500/30",     icon: Zap },
  "bs+live":  { label: "BS + Live",     short: "BS+L", color: "text-yellow-400 bg-yellow-500/15 border-yellow-500/30",     icon: Zap },
  "acc":      { label: "Accumulation",  short: "Acc",  color: "text-blue-400 bg-blue-500/15 border-blue-500/30",           icon: Search },
  "prepump":  { label: "Pre-pump",      short: "PP",   color: "text-purple-400 bg-purple-500/15 border-purple-500/30",     icon: Flame },
  "ara":      { label: "ARA Candidate", short: "ARA",  color: "text-orange-400 bg-orange-500/15 border-orange-500/30",     icon: Zap },
};

function BucketBadge({ bucket, score }: { bucket: string; score?: number | null }) {
  const meta = BUCKET_META[bucket] ?? { label: bucket, short: bucket, color: "text-zinc-400 bg-zinc-700/50 border-zinc-600", icon: Layers };
  return (
    <span className={cn(
      "inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-medium border",
      meta.color,
    )}>
      {meta.short}
      {score != null && <span className="opacity-70">·{score}</span>}
    </span>
  );
}

function bucketCount(buckets: string[]) {
  // bs+live counts as 1 unique bucket; bs and live separately also count as 1
  // ara, acc, prepump each count as their own strategy
  const set = new Set<string>();
  for (const b of buckets) {
    if (b === "bs" || b === "live" || b === "bs+live") set.add("bs_live");
    else set.add(b);
  }
  return set.size;
}

export default function MonitoringPage() {
  return (
    <Suspense>
      <MonitoringContent />
    </Suspense>
  );
}

function MonitoringContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const urlDate = searchParams.get("date") ?? "";

  const [dates, setDates] = useState<string[]>([]);
  const [currentDate, setCurrentDate] = useState(urlDate);
  const [stocks, setStocks] = useState<RadarStock[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [dataDate, setDataDate] = useState<string | null>(null);

  // Load available dates
  useEffect(() => {
    api.getRadarDates().then(d => {
      setDates(d);
      if (!urlDate && d.length > 0) setCurrentDate(d[0]);
    }).catch(() => {});
  }, [urlDate]);

  const load = useCallback((d: string) => {
    if (!d) return;
    setLoading(true);
    setError("");
    api.getRadar({ signal_date: d })
      .then(res => {
        setStocks(res.stocks);
        setDataDate(res.date);
        setLoading(false);
      })
      .catch(e => { setError(e.message); setLoading(false); });
  }, []);

  useEffect(() => {
    if (currentDate) load(currentDate);
  }, [currentDate, load]);

  function handleDateChange(d: string) {
    setCurrentDate(d);
    router.replace(`/monitoring?date=${d}`, { scroll: false });
  }

  const tripleUp = stocks.filter(s => bucketCount(s.buckets) >= 3);
  const doubleUp  = stocks.filter(s => bucketCount(s.buckets) === 2);

  return (
    <div className="max-w-5xl mx-auto p-4 space-y-4">
      {/* Header */}
      <div className="flex items-start justify-between flex-wrap gap-3">
        <div>
          <div className="flex items-center gap-2">
            <Layers size={18} className="text-[var(--accent-foreground)]" />
            <h1 className="text-lg font-bold text-[var(--foreground)]">Signal Radar</h1>
          </div>
          <p className="text-xs text-[var(--muted-foreground)] mt-0.5">
            Saham yang muncul di ≥2 strategi berbeda (BS/Live, Acc, Pre-pump, ARA)
          </p>
        </div>
        {dates.length > 0 && currentDate && (
          <DateNavigator
            dates={dates}
            currentDate={currentDate}
            onDateChange={handleDateChange}
          />
        )}
      </div>

      {/* Legend */}
      <div className="flex flex-wrap gap-2">
        {Object.entries(BUCKET_META).filter(([k]) => k !== "bs" && k !== "bs+live").map(([key, meta]) => (
          <span key={key} className={cn(
            "inline-flex items-center gap-1 px-2 py-1 rounded text-[10px] font-medium border",
            meta.color,
          )}>
            {meta.label}
          </span>
        ))}
        <span className="text-[10px] text-[var(--muted-foreground)] self-center ml-1">
          BS & Live = 1 strategi · ARA = High/Medium only
        </span>
      </div>

      {loading ? (
        <div className="flex items-center justify-center h-48">
          <div className="text-[var(--muted-foreground)] text-sm animate-pulse">Loading...</div>
        </div>
      ) : error ? (
        <p className="text-red-400 text-sm">{error}</p>
      ) : stocks.length === 0 ? (
        <div className="text-center py-12 text-[var(--muted-foreground)] text-sm">
          Tidak ada saham yang muncul di ≥2 strategi pada {dataDate ?? currentDate}.
        </div>
      ) : (
        <div className="space-y-4">
          {/* Summary stats */}
          <div className="grid grid-cols-4 gap-3">
            <div className="bg-[var(--card)] border border-[var(--border)] rounded-lg p-3 text-center">
              <p className="text-xl font-bold text-[var(--foreground)]">{stocks.length}</p>
              <p className="text-xs text-[var(--muted-foreground)]">Total Radar</p>
            </div>
            <div className="bg-[var(--card)] border border-orange-500/20 rounded-lg p-3 text-center">
              <p className="text-xl font-bold text-orange-400">{stocks.filter(s => bucketCount(s.buckets) >= 4).length}</p>
              <p className="text-xs text-[var(--muted-foreground)]">4 Strategi</p>
            </div>
            <div className="bg-[var(--card)] border border-yellow-500/20 rounded-lg p-3 text-center">
              <p className="text-xl font-bold text-yellow-400">{tripleUp.length}</p>
              <p className="text-xs text-[var(--muted-foreground)]">3 Strategi</p>
            </div>
            <div className="bg-[var(--card)] border border-blue-500/20 rounded-lg p-3 text-center">
              <p className="text-xl font-bold text-blue-400">{doubleUp.length}</p>
              <p className="text-xs text-[var(--muted-foreground)]">2 Strategi</p>
            </div>
          </div>

          {/* Stock list */}
          <div className="space-y-2">
            {stocks.map(s => {
              const bCount = bucketCount(s.buckets);
              return (
                <div
                  key={s.ticker}
                  className={cn(
                    "bg-[var(--card)] border rounded-lg p-3",
                    bCount >= 4
                      ? "border-orange-500/40"
                      : bCount >= 3
                      ? "border-yellow-500/30"
                      : "border-[var(--border)]",
                  )}
                >
                  <div className="flex items-center justify-between flex-wrap gap-2">
                    {/* Left: ticker info */}
                    <div className="flex items-center gap-3 min-w-0">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <Link
                            href={`/chart/${s.ticker}`}
                            className="font-semibold text-sm text-[var(--foreground)] hover:text-[var(--accent-foreground)] flex items-center gap-1"
                          >
                            {s.ticker}
                            <ExternalLink size={11} className="opacity-50" />
                          </Link>
                          {bCount >= 4 && (
                            <span className="text-[10px] px-1.5 py-0.5 rounded bg-orange-500/20 text-orange-400 border border-orange-500/30 font-medium">
                              QUAD
                            </span>
                          )}
                          {bCount === 3 && (
                            <span className="text-[10px] px-1.5 py-0.5 rounded bg-yellow-500/20 text-yellow-400 border border-yellow-500/30 font-medium">
                              TRIPLE
                            </span>
                          )}
                        </div>
                        <p className="text-[11px] text-[var(--muted-foreground)] truncate max-w-[200px]">
                          {s.stock_name}
                          {s.sector && <span className="ml-1 text-zinc-500">· {s.sector}</span>}
                        </p>
                      </div>
                    </div>

                    {/* Right: bucket badges */}
                    <div className="flex flex-wrap items-center gap-1.5">
                      {s.buckets.map(b => (
                        <BucketBadge key={b} bucket={b} score={s.signals[b as keyof typeof s.signals]} />
                      ))}
                    </div>
                  </div>

                  {/* Score row */}
                  <div className="mt-2 flex flex-wrap gap-3 text-[10px] text-[var(--muted-foreground)]">
                    {s.signals.bs != null && (
                      <span>BS: <span className="text-emerald-400 font-medium">{s.signals.bs}</span></span>
                    )}
                    {s.signals.live != null && (
                      <span>Live: <span className="text-yellow-400 font-medium">{s.signals.live}</span></span>
                    )}
                    {s.signals.acc != null && (
                      <span>Acc: <span className="text-blue-400 font-medium">{s.signals.acc}</span></span>
                    )}
                    {s.signals.prepump != null && (
                      <span>PP: <span className="text-purple-400 font-medium">{s.signals.prepump}</span></span>
                    )}
                    {s.signals.ara != null && (
                      <span>ARA: <span className="text-orange-400 font-medium">{s.signals.ara}</span></span>
                    )}
                    <span className="ml-auto flex gap-2">
                      {s.signals.prepump != null && (
                        <Link href={`/prepump/${s.ticker}`} className="text-purple-400 hover:underline">PP</Link>
                      )}
                      {s.signals.ara != null && (
                        <Link href={`/ara?date=${dataDate ?? currentDate}`} className="text-orange-400 hover:underline">ARA</Link>
                      )}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
