"use client";

import { useEffect, useState, useMemo, useCallback } from "react";
import { api, PerformanceSummary, DatePerf, Signal } from "@/lib/api";
import { cn } from "@/lib/utils";
import { ChevronDown, ChevronRight } from "lucide-react";

const AVAILABLE_DAYS = [1, 3, 5, 10, 20, 30, 40, 50, 60, 70, 80, 90];

function retColor(v: number) {
  return v > 0 ? "text-green-400" : v < 0 ? "text-red-400" : "text-[var(--muted-foreground)]";
}
function retFmt(v: number) {
  return `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`;
}

interface DateRowProps {
  d: DatePerf;
  selectedDay: number;
  confidence: string;
}

function DateRow({ d, selectedDay, confidence }: DateRowProps) {
  const [open, setOpen] = useState(false);
  const [signals, setSignals] = useState<Signal[]>([]);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setSignals([]);
    try {
      const params: Parameters<typeof api.getSignals>[0] = { signal_date: d.date, per_page: 100 };
      if (confidence) params.confidence = confidence;
      const res = await api.getSignals(params);
      setSignals(res.items);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  }, [d.date, confidence]);

  const handleToggle = () => {
    if (!open) load();
    setOpen((v) => !v);
  };

  return (
    <>
      <tr
        className="border-b border-[var(--border)] hover:bg-[var(--muted)]/30 cursor-pointer"
        onClick={handleToggle}
      >
        <td className="py-2 px-3 font-medium">
          <span className="inline-flex items-center gap-1">
            {open ? <ChevronDown className="w-3.5 h-3.5 opacity-60" /> : <ChevronRight className="w-3.5 h-3.5 opacity-60" />}
            {d.date}
          </span>
        </td>
        <td className="py-2 px-3 text-right text-[var(--muted-foreground)]">{d.count}</td>
        <td className="py-2 px-3 text-right">
          <span className={cn("font-bold", d.win_rate >= 50 ? "text-green-400" : "text-red-400")}>
            {d.win_rate.toFixed(0)}%
          </span>
        </td>
        <td className={cn("py-2 px-3 text-right font-medium", retColor(d.avg_return))}>
          {retFmt(d.avg_return)}
        </td>
        <td className="py-2 px-3 text-right text-green-400">+{d.best.toFixed(1)}%</td>
        <td className={cn("py-2 px-3 text-right", retColor(d.worst))}>{retFmt(d.worst)}</td>
      </tr>

      {open && (
        <tr className="border-b border-[var(--border)] bg-[var(--muted)]/10">
          <td colSpan={6} className="px-3 py-3">
            {loading ? (
              <p className="text-xs text-[var(--muted-foreground)] py-2">Loading...</p>
            ) : signals.length === 0 ? (
              <p className="text-xs text-[var(--muted-foreground)] py-2">Tidak ada data.</p>
            ) : (
              <div className="rounded-lg border border-[var(--border)] overflow-hidden">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-[var(--border)] text-[var(--muted-foreground)] bg-[var(--muted)]/40">
                      <th className="text-left py-1.5 px-2">Ticker</th>
                      <th className="text-left py-1.5 px-2">Nama</th>
                      <th className="text-right py-1.5 px-2">Score</th>
                      <th className="text-right py-1.5 px-2">Entry</th>
                      <th className="text-right py-1.5 px-2">D+{selectedDay} Return</th>
                      <th className="text-right py-1.5 px-2">D+{selectedDay} Close</th>
                    </tr>
                  </thead>
                  <tbody>
                    {signals
                      .map((s) => {
                        const t = s.tracking?.find((tr) => tr.tracking_day === selectedDay);
                        return { s, t };
                      })
                      .sort((a, b) => {
                        const ra = a.t?.price_change_pct ?? null;
                        const rb = b.t?.price_change_pct ?? null;
                        if (ra === null && rb === null) return 0;
                        if (ra === null) return 1;
                        if (rb === null) return -1;
                        return rb - ra;
                      })
                      .map(({ s, t }) => {
                        const ret: number | null = (t?.is_filled && t.price_change_pct !== undefined) ? t.price_change_pct : null;
                        return (
                          <tr key={s.id} className="border-b border-[var(--border)] last:border-0 hover:bg-[var(--muted)]/20">
                            <td className="py-1.5 px-2 font-bold">{s.ticker}</td>
                            <td className="py-1.5 px-2 text-[var(--muted-foreground)] max-w-[180px] truncate">{s.stock_name}</td>
                            <td className="py-1.5 px-2 text-right">{s.total_score}</td>
                            <td className="py-1.5 px-2 text-right">
                              {s.entry_price ? s.entry_price.toLocaleString("id-ID") : "-"}
                            </td>
                            <td className={cn("py-1.5 px-2 text-right font-medium", ret !== null ? retColor(ret) : "text-[var(--muted-foreground)]")}>
                              {ret !== null ? retFmt(ret) : "—"}
                            </td>
                            <td className="py-1.5 px-2 text-right text-[var(--muted-foreground)]">
                              {t?.close_price ? t.close_price.toLocaleString("id-ID") : "—"}
                            </td>
                          </tr>
                        );
                      })}
                  </tbody>
                </table>
              </div>
            )}
          </td>
        </tr>
      )}
    </>
  );
}

export default function PerformancePage() {
  const [perf, setPerf] = useState<PerformanceSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<"tanggal" | "holding">("tanggal");
  const [selectedDay, setSelectedDay] = useState(5);
  const [confidence, setConfidence] = useState("strong");

  const defaultStart = useMemo(() => {
    const d = new Date();
    d.setDate(d.getDate() - 90);
    return d.toISOString().split("T")[0];
  }, []);
  const [startDate, setStartDate] = useState(defaultStart);
  const [endDate, setEndDate] = useState("");

  useEffect(() => {
    async function load() {
      setLoading(true);
      try {
        const data = await api.getPerformance({
          start_date: startDate || undefined,
          end_date: endDate || undefined,
          day: selectedDay,
          confidence: confidence || undefined,
        });
        setPerf(data);
      } catch (e) {
        console.error(e);
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [startDate, endDate, selectedDay, confidence]);

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Signal Performance</h1>

      {/* Filters */}
      <div className="flex items-center gap-3 flex-wrap">
        <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)}
          className="px-2 py-1.5 bg-[var(--card)] border border-[var(--border)] rounded text-sm" />
        <span className="text-[var(--muted-foreground)]">to</span>
        <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)}
          className="px-2 py-1.5 bg-[var(--card)] border border-[var(--border)] rounded text-sm" />
        <select
          value={confidence}
          onChange={(e) => setConfidence(e.target.value)}
          className="px-2 py-1.5 bg-[var(--card)] border border-[var(--border)] rounded text-sm"
        >
          <option value="">All signals</option>
          <option value="strong">Strong only</option>
          <option value="moderate">Moderate only</option>
          <option value="watch">Watch only</option>
        </select>
      </div>

      {loading ? (
        <div className="text-center py-12 text-[var(--muted-foreground)]">Loading...</div>
      ) : !perf ? (
        <div className="text-center py-12 text-[var(--muted-foreground)]">No data available.</div>
      ) : (
        <>
          {/* Summary cards */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-4">
              <p className="text-xs text-[var(--muted-foreground)] mb-1">Total Signals</p>
              <p className="text-2xl font-bold">{perf.total_signals.toLocaleString()}</p>
            </div>
            <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-4">
              <p className="text-xs text-[var(--muted-foreground)] mb-1">Completed (D+30)</p>
              <p className="text-2xl font-bold">{perf.completed_signals.toLocaleString()}</p>
            </div>
            <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-4">
              <p className="text-xs text-[var(--muted-foreground)] mb-1">Win Rate (D+{selectedDay})</p>
              <p className={cn("text-2xl font-bold", perf.overall_win_rate >= 50 ? "text-green-400" : "text-red-400")}>
                {perf.overall_win_rate.toFixed(1)}%
              </p>
            </div>
            <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-4">
              <p className="text-xs text-[var(--muted-foreground)] mb-1">Avg Return (D+{selectedDay})</p>
              <p className={cn("text-2xl font-bold", perf.avg_return_pct >= 0 ? "text-green-400" : "text-red-400")}>
                {perf.avg_return_pct >= 0 ? "+" : ""}{perf.avg_return_pct.toFixed(2)}%
              </p>
            </div>
          </div>

          {/* Tabs */}
          <div className="flex gap-1 border-b border-[var(--border)]">
            {(["tanggal", "holding"] as const).map((t) => (
              <button key={t} onClick={() => setTab(t)}
                className={cn("px-4 py-2 text-sm font-medium border-b-2 -mb-px transition-colors",
                  tab === t
                    ? "border-[var(--accent-foreground)] text-[var(--foreground)]"
                    : "border-transparent text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
                )}>
                {t === "tanggal" ? "Per Tanggal Signal" : "Per Holding Period"}
              </button>
            ))}
          </div>

          {/* Tab: Per Tanggal Signal */}
          {tab === "tanggal" && (
            <>
              {/* D+N selector */}
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-xs text-[var(--muted-foreground)]">Holding period:</span>
                {AVAILABLE_DAYS.map((d) => {
                  const hasData = perf.by_day?.some((b) => b.day === d);
                  return (
                    <button
                      key={d}
                      onClick={() => setSelectedDay(d)}
                      disabled={!hasData}
                      className={cn(
                        "px-2.5 py-1 text-xs rounded font-medium transition-colors",
                        selectedDay === d
                          ? "bg-[var(--accent-foreground)] text-[var(--background)]"
                          : hasData
                          ? "bg-[var(--muted)] text-[var(--foreground)] hover:bg-[var(--muted)]/70"
                          : "bg-[var(--muted)]/30 text-[var(--muted-foreground)] cursor-not-allowed opacity-40"
                      )}
                    >
                      D+{d}
                    </button>
                  );
                })}
              </div>

              {perf.by_date && perf.by_date.length > 0 ? (
                <div className="rounded-xl border border-[var(--border)] overflow-hidden bg-[var(--card)]">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-[var(--border)] text-[var(--muted-foreground)] text-xs bg-[var(--muted)]/30">
                        <th className="text-left py-2 px-3">Tanggal</th>
                        <th className="text-right py-2 px-3">Signals</th>
                        <th className="text-right py-2 px-3">D+{selectedDay} WR</th>
                        <th className="text-right py-2 px-3">D+{selectedDay} Avg</th>
                        <th className="text-right py-2 px-3">Best</th>
                        <th className="text-right py-2 px-3">Worst</th>
                      </tr>
                    </thead>
                    <tbody>
                      {perf.by_date.map((d: DatePerf) => (
                        <DateRow key={d.date} d={d} selectedDay={selectedDay} confidence={confidence} />
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="text-sm text-[var(--muted-foreground)]">Belum ada data untuk D+{selectedDay}.</p>
              )}
            </>
          )}

          {/* Tab: Per Holding Period */}
          {tab === "holding" && (
            <div className="space-y-3">
              {perf.by_day && perf.by_day.length > 0 ? (
                <div className="rounded-xl border border-[var(--border)] overflow-hidden bg-[var(--card)]">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-[var(--border)] text-[var(--muted-foreground)] text-xs bg-[var(--muted)]/30">
                        <th className="text-left py-2 px-3">Holding</th>
                        <th className="text-right py-2 px-3">Signals</th>
                        <th className="text-right py-2 px-3">Win Rate</th>
                        <th className="text-right py-2 px-3">Avg Return</th>
                        <th className="text-right py-2 px-3">Best</th>
                        <th className="text-right py-2 px-3">Worst</th>
                      </tr>
                    </thead>
                    <tbody>
                      {perf.by_day.map((d) => (
                        <tr key={d.day} className="border-b border-[var(--border)] hover:bg-[var(--muted)]/30">
                          <td className="py-2 px-3 font-bold">D+{d.day}</td>
                          <td className="py-2 px-3 text-right text-[var(--muted-foreground)]">{d.tracked}</td>
                          <td className="py-2 px-3 text-right">
                            <span className={cn("font-bold", d.win_rate >= 50 ? "text-green-400" : "text-red-400")}>
                              {d.win_rate.toFixed(1)}%
                            </span>
                          </td>
                          <td className={cn("py-2 px-3 text-right font-medium", retColor(d.avg_return))}>
                            {retFmt(d.avg_return)}
                          </td>
                          <td className="py-2 px-3 text-right text-green-400">+{d.best.toFixed(1)}%</td>
                          <td className={cn("py-2 px-3 text-right", retColor(d.worst))}>{retFmt(d.worst)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="text-sm text-[var(--muted-foreground)]">Belum ada data holding period.</p>
              )}
              <p className="text-xs text-[var(--muted-foreground)]">
                D+30 ke atas akan terisi seiring berjalannya waktu.
              </p>
            </div>
          )}

          <p className="text-xs text-[var(--muted-foreground)]">
            Win Rate = % sinyal dengan harga close D+N lebih tinggi dari harga entry.
          </p>
        </>
      )}
    </div>
  );
}
