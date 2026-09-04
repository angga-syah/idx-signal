"use client";

import { Suspense, useEffect, useState, useCallback, useMemo } from "react";
import { useSearchParams, useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import Link from "next/link";
import { Zap, TrendingUp, AlertTriangle, RefreshCw, Info, BarChart2, ChevronDown, ChevronUp, History } from "lucide-react";
import { DateNavigator } from "@/components/ui/date-navigator";

/* ── types ──────────────────────────────────────────────────────────── */
interface DayPerf { day: number; tracked: number; win_rate: number; avg_return: number; best: number; worst: number; }
interface PrepumpPerfSignal {
  id: number; ticker: string; stock_name: string; signal_date: string;
  confidence: string; total_score: number; entry_price: number;
  asing_streak: number | null; bandar_accdist: string | null;
  has_broken_out: boolean; breakout_pct: number | null;
  d5_return: number | null; d10_return: number | null;
  d20_return: number | null; d30_return: number | null;
}
interface PrepumpPerf {
  total_signals: number; overall_win_rate: number; avg_return_pct: number;
  ref_day: number; by_day: DayPerf[]; signals: PrepumpPerfSignal[];
}
interface DailySummaryPP {
  date: string; count: number; avgScore: number;
  d5WR: number | null; d5Avg: number | null;
  d10WR: number | null; d10Avg: number | null;
  d20WR: number | null; d20Avg: number | null;
  d30WR: number | null; d30Avg: number | null;
  signals: PrepumpPerfSignal[];
}

interface PrepumpSignal {
  id: number;
  ticker: string;
  stock_name: string;
  signal_date: string;
  total_score: number;
  confidence: string;
  asing_streak: number | null;
  bandar_accdist: string | null;
  stockbit_score: number | null;
  number_broker_buysell: number | null;
  price_range_5d_pct: number | null;
  volume_trend: string | null;
  above_ma20: boolean;
  entry_price: number;
  stop_loss: number;
  target_1: number;
  target_2: number | null;
  has_broken_out: boolean;
  breakout_pct: number | null;
}

interface PrepumpResponse {
  total: number;
  page: number;
  per_page: number;
  pages: number;
  items: PrepumpSignal[];
}

/* ── helpers ─────────────────────────────────────────────────────────── */
function fmtPrice(n: number) {
  return n >= 1000 ? n.toLocaleString("id-ID") : n.toFixed(0);
}

function confBadge(c: string) {
  const map: Record<string, string> = {
    strong:   "bg-green-500/20 text-green-400 border border-green-500/30",
    moderate: "bg-yellow-500/20 text-yellow-400 border border-yellow-500/30",
    watch:    "bg-gray-500/20 text-gray-400 border border-gray-500/30",
  };
  return (
    <span className={cn("px-1.5 py-0.5 rounded text-[10px] font-bold uppercase", map[c] ?? map.watch)}>
      {c}
    </span>
  );
}

function bandarBadge(accdist: string | null) {
  if (!accdist) return null;
  const lower = accdist.toLowerCase();
  const cls = lower.includes("strong acc")
    ? "bg-emerald-500/25 text-emerald-300 border border-emerald-500/40"
    : lower.includes("acc")
    ? "bg-teal-500/20 text-teal-300 border border-teal-500/30"
    : lower.includes("dist")
    ? "bg-red-500/20 text-red-400 border border-red-500/30"
    : "bg-gray-500/15 text-gray-400 border border-gray-500/20";
  return (
    <span className={cn("px-1.5 py-0.5 rounded text-[10px] font-semibold", cls)}>
      {accdist}
    </span>
  );
}

function asingBadge(streak: number | null) {
  if (!streak || streak < 1) return null;
  const cls = streak >= 5
    ? "bg-blue-500/25 text-blue-300 border border-blue-500/40"
    : streak >= 3
    ? "bg-blue-500/15 text-blue-400 border border-blue-500/25"
    : "bg-blue-500/10 text-blue-500 border border-blue-500/15";
  return (
    <span className={cn("px-1.5 py-0.5 rounded text-[10px] font-semibold", cls)}>
      Asing {streak}d
    </span>
  );
}

function volTrendBadge(vt: string | null) {
  if (!vt) return null;
  const cls = vt === "rising"
    ? "text-green-400"
    : vt === "falling"
    ? "text-red-400"
    : "text-gray-500";
  return <span className={cn("text-[10px]", cls)}>{vt === "rising" ? "↑vol" : vt === "falling" ? "↓vol" : "—"}</span>;
}

/* ── main ────────────────────────────────────────────────────────────── */
export default function PrepumpPage() {
  return (
    <Suspense fallback={<div className="text-center py-12 text-[var(--muted-foreground)]">Loading...</div>}>
      <PrepumpContent />
    </Suspense>
  );
}

function PrepumpContent() {
  const searchParams = useSearchParams();
  const router = useRouter();

  const [activeTab, setActiveTab] = useState<"signals"|"performance">("signals");
  const [data, setData]           = useState<PrepumpResponse | null>(null);
  const [loading, setLoading]     = useState(true);
  const [error, setError]         = useState<string | null>(null);
  const [regime, setRegime]       = useState<{ is_bullish: boolean; ihsg: number; ema50: number; regime: string } | null>(null);
  const [expandedRows, setExpandedRows] = useState<Set<string>>(new Set());
  const [signalDates, setSignalDates] = useState<string[]>([]);
  const [signalDate, setSignalDate]   = useState<string>("");

  const page = parseInt(searchParams.get("page") ?? "1");
  const conf = searchParams.get("confidence") ?? "";
  const urlDate = searchParams.get("date") ?? "";

  // Load available dates once
  useEffect(() => {
    api.getPrepumpDates().then(dates => {
      setSignalDates(dates);
      if (dates.length && !urlDate) setSignalDate(dates[0]);
      else if (urlDate) setSignalDate(urlDate);
    });
  }, []);

  const handleDateChange = useCallback((d: string) => {
    setSignalDate(d);
    const params = new URLSearchParams(searchParams.toString());
    if (d) params.set("date", d); else params.delete("date");
    params.delete("page");
    router.push(`?${params.toString()}`);
  }, [searchParams, router]);

  const load = useCallback(async () => {
    if (!signalDate) return;
    setLoading(true);
    setError(null);
    try {
      const [res, health] = await Promise.all([
        fetch(`/api/v1/signals/prepump/list?signal_date=${signalDate}&page=${page}&per_page=50${conf ? `&confidence=${conf}` : ""}`).then(r => r.json()),
        fetch("/api/v1/signals/risk/portfolio-health").then(r => r.json()).catch(() => null),
      ]);
      setData(res);
      if (health) {
        setRegime({
          is_bullish: !health.signals_blocked,
          ihsg:       health.ihsg_close ?? 0,
          ema50:      health.ema50 ?? 0,
          regime:     health.ihsg_regime ?? "unknown",
        });
      }
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to load");
    } finally {
      setLoading(false);
    }
  }, [page, conf, signalDate]);


  useEffect(() => { if (signalDate) load(); }, [load, signalDate]);

  function setPage(p: number) {
    const params = new URLSearchParams(searchParams.toString());
    params.set("page", String(p));
    router.push(`?${params.toString()}`);
  }

  function setConf(c: string) {
    const params = new URLSearchParams(searchParams.toString());
    if (c) params.set("confidence", c); else params.delete("confidence");
    params.delete("page");
    router.push(`?${params.toString()}`);
  }

  return (
    <div className="p-4 md:p-6 max-w-7xl mx-auto space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-xl font-bold flex items-center gap-2">
            <Zap size={20} className="text-yellow-400" />
            Pre-pump Signals
          </h1>
          <p className="text-xs text-[var(--muted-foreground)] mt-0.5">
            Deteksi akumulasi smart money SEBELUM harga breakout
          </p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          {signalDate && signalDates.length > 0 && (
            <DateNavigator
              currentDate={signalDate}
              dates={signalDates}
              onDateChange={handleDateChange}
            />
          )}
          {activeTab === "signals" && (
            <button
              onClick={load}
              className="flex items-center gap-1.5 px-3 py-1.5 text-xs rounded-lg bg-[var(--muted)] hover:bg-[var(--accent)] transition-colors"
            >
              <RefreshCw size={13} className={loading ? "animate-spin" : ""} />
              Refresh
            </button>
          )}
        </div>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 border-b border-[var(--border)]">
        {([["signals","Sinyal"], ["performance","Performance"]] as const).map(([t, label]) => (
          <button
            key={t}
            onClick={() => setActiveTab(t)}
            className={cn(
              "px-4 py-2 text-sm font-medium transition-colors border-b-2 -mb-px",
              activeTab === t
                ? "border-yellow-400 text-yellow-400"
                : "border-transparent text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
            )}
          >
            {t === "performance" && <BarChart2 size={13} className="inline mr-1.5 -mt-0.5" />}
            {label}
          </button>
        ))}
      </div>

      {/* IHSG Regime Banner */}
      {regime && (
        <div className={cn(
          "flex items-center gap-3 px-4 py-3 rounded-lg border text-sm",
          regime.is_bullish
            ? "bg-green-500/10 border-green-500/30 text-green-300"
            : "bg-red-500/10 border-red-500/30 text-red-300"
        )}>
          {regime.is_bullish
            ? <TrendingUp size={16} />
            : <AlertTriangle size={16} />}
          <span className="font-semibold">
            IHSG {regime.regime.toUpperCase()}
          </span>
          <span className="text-[var(--muted-foreground)] text-xs">
            IHSG {regime.ihsg.toLocaleString("id-ID", { maximumFractionDigits: 0 })} | EMA50 {regime.ema50.toLocaleString("id-ID", { maximumFractionDigits: 0 })}
          </span>
          {!regime.is_bullish && (
            <span className="ml-auto text-xs font-medium">
              ⚠️ Pasar koreksi — sinyal tetap aktif, sizing lebih kecil
            </span>
          )}
        </div>
      )}

      {/* ── PERFORMANCE TAB ────────────────────────────────────────── */}
      {activeTab === "performance" && <PerformancePanelPP />}

      {/* ── SIGNALS TAB ─────────────────────────────────────────────── */}
      {activeTab === "signals" && <>

      {/* Strategy explanation */}
      <div className="flex items-start gap-2 px-3 py-2 rounded-lg bg-[var(--muted)]/40 border border-[var(--border)] text-xs text-[var(--muted-foreground)]">
        <Info size={13} className="mt-0.5 shrink-0 text-yellow-400" />
        <span>
          <strong className="text-[var(--foreground)]">Cara baca:</strong> Sinyal ini muncul saat bandar/Asing sedang diam-diam beli (akumulasi),
          harga masih flat, dan belum ada breakout. Masuk di sini = masuk step 1–2 siklus bandar, bukan step 3 (sudah naik).
          Stop loss lebih lebar (−7%) karena masuk lebih awal.
        </span>
      </div>

      {/* Filters */}
      <div className="flex items-center gap-2 flex-wrap">
        <span className="text-xs text-[var(--muted-foreground)]">Filter:</span>
        {["", "strong", "moderate", "watch"].map(c => (
          <button
            key={c}
            onClick={() => setConf(c)}
            className={cn(
              "px-3 py-1 rounded-lg text-xs transition-colors",
              conf === c
                ? "bg-[var(--accent)] text-[var(--accent-foreground)] font-medium"
                : "bg-[var(--muted)] text-[var(--muted-foreground)] hover:bg-[var(--accent)]/50"
            )}
          >
            {c === "" ? "Semua" : c.charAt(0).toUpperCase() + c.slice(1)}
          </button>
        ))}
        {data && (
          <span className="ml-auto text-xs text-[var(--muted-foreground)]">
            {data.total} signal
          </span>
        )}
      </div>

      {/* Table */}
      {error && (
        <div className="text-center py-8 text-red-400 text-sm">{error}</div>
      )}

      {!error && loading && (
        <div className="text-center py-12 text-[var(--muted-foreground)] text-sm">Loading...</div>
      )}

      {!error && !loading && data?.items.length === 0 && (
        <div className="text-center py-12 text-[var(--muted-foreground)] text-sm">
          {regime && !regime.is_bullish
            ? "Tidak ada signal — IHSG bearish, semua signal diblokir."
            : "Tidak ada pre-pump signal untuk kriteria ini."}
        </div>
      )}

      {!error && !loading && data && data.items.length > 0 && (
        <div className="overflow-x-auto rounded-xl border border-[var(--border)]">
          <table className="w-full text-xs">
            <thead className="bg-[var(--muted)]/60 border-b border-[var(--border)]">
              <tr>
                <th className="text-left px-3 py-2.5 font-semibold text-[var(--muted-foreground)]">Saham</th>
                <th className="text-right px-3 py-2.5 font-semibold text-[var(--muted-foreground)]">Score</th>
                <th className="px-3 py-2.5 font-semibold text-[var(--muted-foreground)]">Smart Money</th>
                <th className="text-right px-3 py-2.5 font-semibold text-[var(--muted-foreground)]">Range 5d</th>
                <th className="text-right px-3 py-2.5 font-semibold text-[var(--muted-foreground)]">Entry</th>
                <th className="text-right px-3 py-2.5 font-semibold text-[var(--muted-foreground)]">SL</th>
                <th className="text-right px-3 py-2.5 font-semibold text-[var(--muted-foreground)]">TP1</th>
                <th className="text-right px-3 py-2.5 font-semibold text-[var(--muted-foreground)]">TP2</th>
                <th className="text-center px-3 py-2.5 font-semibold text-[var(--muted-foreground)]">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {data.items.map(s => (
                <tr key={s.id} className="hover:bg-[var(--muted)]/30 transition-colors">
                  <td className="px-3 py-2.5">
                    <div className="flex flex-col gap-0.5">
                      <div className="flex items-center gap-1.5">
                        <Link href={`/chart/${s.ticker}`} className="font-bold text-[var(--accent-foreground)] hover:underline">{s.ticker}</Link>
                        <Link href={`/prepump/${s.ticker}`} className="text-[var(--muted-foreground)] hover:text-blue-400" title="History"><History size={11} /></Link>
                      </div>
                      <span className="text-[10px] text-[var(--muted-foreground)] truncate max-w-[120px]">{s.stock_name}</span>
                      <span className="text-[10px] text-[var(--muted-foreground)]">{s.signal_date}</span>
                    </div>
                  </td>
                  <td className="px-3 py-2.5 text-right">
                    <div className="flex flex-col items-end gap-1">
                      <span className={cn(
                        "font-bold text-sm",
                        s.total_score >= 70 ? "text-green-400"
                          : s.total_score >= 55 ? "text-yellow-400"
                          : "text-[var(--foreground)]"
                      )}>
                        {s.total_score.toFixed(0)}
                      </span>
                      {confBadge(s.confidence)}
                    </div>
                  </td>
                  <td className="px-3 py-2.5">
                    <div className="flex flex-wrap gap-1 max-w-[160px]">
                      {asingBadge(s.asing_streak)}
                      {bandarBadge(s.bandar_accdist)}
                      {s.above_ma20 && (
                        <span className="px-1.5 py-0.5 rounded text-[10px] bg-purple-500/15 text-purple-400 border border-purple-500/20">
                          &gt;MA20
                        </span>
                      )}
                      {volTrendBadge(s.volume_trend)}
                    </div>
                  </td>
                  <td className="px-3 py-2.5 text-right">
                    <span className={cn(
                      "font-medium",
                      (s.price_range_5d_pct ?? 99) < 2 ? "text-green-400"
                        : (s.price_range_5d_pct ?? 99) < 4 ? "text-yellow-400"
                        : "text-[var(--muted-foreground)]"
                    )}>
                      {s.price_range_5d_pct != null ? `${s.price_range_5d_pct.toFixed(1)}%` : "—"}
                    </span>
                  </td>
                  <td className="px-3 py-2.5 text-right font-mono font-medium">
                    {fmtPrice(s.entry_price)}
                  </td>
                  <td className="px-3 py-2.5 text-right font-mono text-red-400">
                    {fmtPrice(s.stop_loss)}
                  </td>
                  <td className="px-3 py-2.5 text-right font-mono text-green-400">
                    {fmtPrice(s.target_1)}
                  </td>
                  <td className="px-3 py-2.5 text-right font-mono text-emerald-400">
                    {s.target_2 ? fmtPrice(s.target_2) : "—"}
                  </td>
                  <td className="px-3 py-2.5 text-center">
                    {s.has_broken_out ? (
                      <span className="px-2 py-0.5 rounded bg-green-500/20 text-green-300 text-[10px] font-bold">
                        BO +{s.breakout_pct?.toFixed(1)}%
                      </span>
                    ) : (
                      <span className="px-2 py-0.5 rounded bg-blue-500/10 text-blue-400 text-[10px]">
                        Waiting
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Pagination */}
      {data && data.pages > 1 && (
        <div className="flex items-center justify-center gap-2 pt-2">
          <button
            disabled={page <= 1}
            onClick={() => setPage(page - 1)}
            className="px-3 py-1 rounded bg-[var(--muted)] text-xs disabled:opacity-40 hover:bg-[var(--accent)] transition-colors"
          >
            ‹ Prev
          </button>
          <span className="text-xs text-[var(--muted-foreground)]">
            {page} / {data.pages}
          </span>
          <button
            disabled={page >= data.pages}
            onClick={() => setPage(page + 1)}
            className="px-3 py-1 rounded bg-[var(--muted)] text-xs disabled:opacity-40 hover:bg-[var(--accent)] transition-colors"
          >
            Next ›
          </button>
        </div>
      )}
      </> /* end signals tab */}
    </div>
  );
}

/* ── helpers ─────────────────────────────────────────────────────────── */
function RetCell({ val }: { val?: number | null }) {
  if (val == null) return <span className="text-[var(--muted-foreground)]">—</span>;
  return (
    <span className={val >= 0 ? "text-green-400" : "text-red-400"}>
      {val >= 0 ? "+" : ""}{val.toFixed(1)}%
    </span>
  );
}

function WRCell({ wr }: { wr: number | null }) {
  if (wr == null) return <span className="text-[var(--muted-foreground)]">—</span>;
  return (
    <span className={cn("font-medium", wr >= 50 ? "text-green-400" : "text-red-400")}>
      {wr.toFixed(0)}%
    </span>
  );
}

function scoreColor(s: number) {
  if (s >= 70) return "text-green-400";
  if (s >= 55) return "text-yellow-400";
  return "text-[var(--muted-foreground)]";
}

/* ── PerformancePanelPP ──────────────────────────────────────────────── */
function PerformancePanelPP() {
  const [perf, setPerf] = useState<PrepumpPerf | null>(null);
  const [loading, setLoading] = useState(true);
  const [perfConf, setPerfConf] = useState("");
  const [expandedDate, setExpandedDate] = useState<string | null>(null);

  const defaultStart = useMemo(() => {
    const d = new Date();
    d.setDate(d.getDate() - 90);
    return d.toISOString().split("T")[0];
  }, []);
  const [startDate, setStartDate] = useState(defaultStart);
  const [endDate, setEndDate] = useState("");

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (startDate) params.set("start_date", startDate);
    if (endDate)   params.set("end_date", endDate);
    if (perfConf)  params.set("confidence", perfConf);
    fetch(`/api/v1/signals/prepump/performance?${params}`)
      .then(r => r.json())
      .then(setPerf)
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [startDate, endDate, perfConf]);

  const dailySummaries = useMemo((): DailySummaryPP[] => {
    if (!perf?.signals.length) return [];
    const byDate = new Map<string, PrepumpPerfSignal[]>();
    for (const s of perf.signals) {
      if (!byDate.has(s.signal_date)) byDate.set(s.signal_date, []);
      byDate.get(s.signal_date)!.push(s);
    }
    const wr = (rs: number[]) => rs.length ? (rs.filter(r => r > 0).length / rs.length) * 100 : null;
    const avg = (rs: number[]) => rs.length ? rs.reduce((a, b) => a + b, 0) / rs.length : null;

    return Array.from(byDate.entries()).map(([date, rows]) => ({
      date,
      count: rows.length,
      avgScore: Math.round(rows.reduce((a, b) => a + b.total_score, 0) / rows.length),
      d5WR:  wr(rows.filter(r => r.d5_return  != null).map(r => r.d5_return!)),
      d5Avg: avg(rows.filter(r => r.d5_return  != null).map(r => r.d5_return!)),
      d10WR:  wr(rows.filter(r => r.d10_return != null).map(r => r.d10_return!)),
      d10Avg: avg(rows.filter(r => r.d10_return != null).map(r => r.d10_return!)),
      d20WR:  wr(rows.filter(r => r.d20_return != null).map(r => r.d20_return!)),
      d20Avg: avg(rows.filter(r => r.d20_return != null).map(r => r.d20_return!)),
      d30WR:  wr(rows.filter(r => r.d30_return != null).map(r => r.d30_return!)),
      d30Avg: avg(rows.filter(r => r.d30_return != null).map(r => r.d30_return!)),
      signals: rows,
    })).sort((a, b) => b.date.localeCompare(a.date));
  }, [perf]);

  if (loading) return <div className="text-center py-12 text-[var(--muted-foreground)] text-sm">Loading performance...</div>;
  if (!perf)   return <div className="text-center py-12 text-[var(--muted-foreground)] text-sm">No data.</div>;

  return (
    <div className="space-y-4">
      {/* Filters */}
      <div className="flex items-center gap-3 flex-wrap">
        <input type="date" value={startDate} onChange={e => setStartDate(e.target.value)}
          className="px-2 py-1.5 bg-[var(--card)] border border-[var(--border)] rounded text-sm" />
        <span className="text-[var(--muted-foreground)] text-sm">to</span>
        <input type="date" value={endDate} onChange={e => setEndDate(e.target.value)}
          className="px-2 py-1.5 bg-[var(--card)] border border-[var(--border)] rounded text-sm" />
        <select value={perfConf} onChange={e => setPerfConf(e.target.value)}
          className="px-2 py-1.5 bg-[var(--card)] border border-[var(--border)] rounded text-sm">
          <option value="strong">Strong only</option>
          <option value="moderate">Moderate only</option>
          <option value="watch">Watch only</option>
          <option value="">All confidence</option>
        </select>
      </div>

      {/* Overall summary cards */}
      {perf.by_day.length > 0 && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-3">
            <p className="text-xs text-[var(--muted-foreground)]">Total Signals</p>
            <p className="text-xl font-bold">{perf.total_signals}</p>
          </div>
          {perf.by_day.map(d => (
            <div key={d.day} className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-3">
              <p className="text-xs text-[var(--muted-foreground)]">D+{d.day} WR ({d.tracked})</p>
              <p className={cn("text-xl font-bold", d.win_rate >= 50 ? "text-green-400" : "text-red-400")}>
                {d.win_rate.toFixed(1)}%
              </p>
              <p className={cn("text-xs", d.avg_return >= 0 ? "text-green-400" : "text-red-400")}>
                Avg {d.avg_return >= 0 ? "+" : ""}{d.avg_return.toFixed(1)}%
              </p>
            </div>
          ))}
        </div>
      )}

      {/* Per-date table */}
      {dailySummaries.length > 0 && (
        <div className="space-y-1">
          <h2 className="font-semibold text-sm text-[var(--muted-foreground)] uppercase tracking-wide">
            Per Tanggal ({dailySummaries.length} hari)
          </h2>

          {/* Desktop */}
          <div className="hidden md:block rounded-xl border border-[var(--border)] overflow-hidden bg-[var(--card)]">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--border)] text-[var(--muted-foreground)] text-xs bg-[var(--muted)]/30">
                  <th className="text-left py-2 px-3">Tanggal</th>
                  <th className="text-right py-2 px-2">Sig</th>
                  <th className="text-right py-2 px-2">Score</th>
                  <th className="text-right py-2 px-2 text-blue-400/80">D+5 WR</th>
                  <th className="text-right py-2 px-2">D+5 Avg</th>
                  <th className="text-right py-2 px-2 text-blue-400/80">D+10 WR</th>
                  <th className="text-right py-2 px-2">D+10 Avg</th>
                  <th className="text-right py-2 px-2 text-blue-400/80">D+20 WR</th>
                  <th className="text-right py-2 px-2">D+20 Avg</th>
                  <th className="text-right py-2 px-2 text-blue-400/80">D+30 WR</th>
                  <th className="text-right py-2 px-2">D+30 Avg</th>
                  <th className="w-6"></th>
                </tr>
              </thead>
              <tbody>
                {dailySummaries.map(ds => (
                  <PPDailyRow
                    key={ds.date}
                    ds={ds}
                    expanded={expandedDate === ds.date}
                    onToggle={() => setExpandedDate(expandedDate === ds.date ? null : ds.date)}
                  />
                ))}
              </tbody>
            </table>
          </div>

          {/* Mobile */}
          <div className="md:hidden space-y-2">
            {dailySummaries.map(ds => (
              <PPDailyMobileCard
                key={ds.date}
                ds={ds}
                expanded={expandedDate === ds.date}
                onToggle={() => setExpandedDate(expandedDate === ds.date ? null : ds.date)}
              />
            ))}
          </div>
        </div>
      )}

      <p className="text-xs text-[var(--muted-foreground)]">
        D+N = return setelah N hari trading. WR = win rate (% sinyal yang naik). Klik tanggal untuk detail per saham.
      </p>
    </div>
  );
}

function PPDailyRow({ ds, expanded, onToggle }: { ds: DailySummaryPP; expanded: boolean; onToggle: () => void }) {
  return (
    <>
      <tr onClick={onToggle} className="border-b border-[var(--border)] hover:bg-[var(--muted)] cursor-pointer">
        <td className="py-2 px-3 font-medium">{ds.date}</td>
        <td className="py-2 px-2 text-right">{ds.count}</td>
        <td className={cn("py-2 px-2 text-right font-bold", scoreColor(ds.avgScore))}>{ds.avgScore}</td>
        <td className="py-2 px-2 text-right"><WRCell wr={ds.d5WR} /></td>
        <td className="py-2 px-2 text-right"><RetCell val={ds.d5Avg} /></td>
        <td className="py-2 px-2 text-right"><WRCell wr={ds.d10WR} /></td>
        <td className="py-2 px-2 text-right"><RetCell val={ds.d10Avg} /></td>
        <td className="py-2 px-2 text-right"><WRCell wr={ds.d20WR} /></td>
        <td className="py-2 px-2 text-right"><RetCell val={ds.d20Avg} /></td>
        <td className="py-2 px-2 text-right"><WRCell wr={ds.d30WR} /></td>
        <td className="py-2 px-2 text-right"><RetCell val={ds.d30Avg} /></td>
        <td className="py-2 px-1">{expanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}</td>
      </tr>
      {expanded && (
        <tr>
          <td colSpan={12} className="bg-[var(--muted)]/50 p-0">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[var(--border)]/50 text-[var(--muted-foreground)]">
                  <th className="text-left py-1.5 px-3">Ticker</th>
                  <th className="text-right py-1.5 px-2">Score</th>
                  <th className="text-center py-1.5 px-2">Conf</th>
                  <th className="text-center py-1.5 px-2">Asing</th>
                  <th className="text-center py-1.5 px-2">Accdist</th>
                  <th className="text-center py-1.5 px-2">Breakout</th>
                  <th className="text-right py-1.5 px-2">D+5</th>
                  <th className="text-right py-1.5 px-2">D+10</th>
                  <th className="text-right py-1.5 px-2">D+20</th>
                  <th className="text-right py-1.5 px-2">D+30</th>
                </tr>
              </thead>
              <tbody>
                {ds.signals.map(s => (
                  <tr key={s.id} className="border-b border-[var(--border)]/30 hover:bg-[var(--muted)]/30">
                    <td className="py-1.5 px-3">
                      <div className="flex items-center gap-1.5">
                        <Link href={`/chart/${s.ticker}`} className="font-bold text-[var(--accent-foreground)] hover:underline">{s.ticker}</Link>
                        <Link href={`/prepump/${s.ticker}`} className="text-[var(--muted-foreground)] hover:text-blue-400"><History size={10} /></Link>
                      </div>
                    </td>
                    <td className={cn("py-1.5 px-2 text-right font-bold", scoreColor(s.total_score))}>{s.total_score.toFixed(0)}</td>
                    <td className="py-1.5 px-2 text-center">
                      <span className={cn("px-1.5 py-0.5 rounded text-[10px] font-medium",
                        s.confidence === "strong" ? "bg-green-500/20 text-green-400" :
                        s.confidence === "moderate" ? "bg-yellow-500/20 text-yellow-400" :
                        "bg-gray-500/20 text-gray-400"
                      )}>{s.confidence}</span>
                    </td>
                    <td className="py-1.5 px-2 text-center text-[var(--muted-foreground)]">
                      {s.asing_streak != null ? `${s.asing_streak}d` : "—"}
                    </td>
                    <td className="py-1.5 px-2 text-center">
                      {s.bandar_accdist
                        ? <span className={cn("text-[10px]", s.bandar_accdist.includes("Strong") ? "text-green-400" : "text-blue-400")}>{s.bandar_accdist}</span>
                        : <span className="text-[var(--muted-foreground)]">—</span>}
                    </td>
                    <td className="py-1.5 px-2 text-center">
                      {s.has_broken_out
                        ? <span className="text-green-400">✓{s.breakout_pct != null ? ` +${s.breakout_pct.toFixed(0)}%` : ""}</span>
                        : <span className="text-[var(--muted-foreground)]">—</span>}
                    </td>
                    <td className="py-1.5 px-2 text-right"><RetCell val={s.d5_return} /></td>
                    <td className="py-1.5 px-2 text-right"><RetCell val={s.d10_return} /></td>
                    <td className="py-1.5 px-2 text-right"><RetCell val={s.d20_return} /></td>
                    <td className="py-1.5 px-2 text-right"><RetCell val={s.d30_return} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </td>
        </tr>
      )}
    </>
  );
}

function PPDailyMobileCard({ ds, expanded, onToggle }: { ds: DailySummaryPP; expanded: boolean; onToggle: () => void }) {
  return (
    <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] overflow-hidden">
      <div onClick={onToggle} className="flex items-center justify-between p-3 cursor-pointer hover:bg-[var(--muted)]/30">
        <div>
          <p className="font-medium text-sm">{ds.date}</p>
          <p className="text-xs text-[var(--muted-foreground)]">{ds.count} sinyal · avg score {ds.avgScore}</p>
        </div>
        <div className="flex items-center gap-3">
          <div className="text-right">
            <p className="text-[10px] text-[var(--muted-foreground)]">D+5 WR</p>
            <WRCell wr={ds.d5WR} />
          </div>
          <div className="text-right">
            <p className="text-[10px] text-[var(--muted-foreground)]">D+10 WR</p>
            <WRCell wr={ds.d10WR} />
          </div>
          {expanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
        </div>
      </div>
      {expanded && (
        <div className="border-t border-[var(--border)] divide-y divide-[var(--border)]/50">
          {ds.signals.map(s => (
            <div key={s.id} className="px-3 py-2 text-xs flex items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 min-w-0">
                <Link href={`/chart/${s.ticker}`} className="font-bold text-[var(--accent-foreground)] hover:underline shrink-0">{s.ticker}</Link>
                <span className={cn("px-1 py-0.5 rounded text-[9px]",
                  s.confidence === "strong" ? "bg-green-500/20 text-green-400" :
                  s.confidence === "moderate" ? "bg-yellow-500/20 text-yellow-400" :
                  "bg-gray-500/20 text-gray-400"
                )}>{s.confidence}</span>
                {s.has_broken_out && <span className="text-green-400">✓BO</span>}
              </div>
              <div className="flex gap-2 text-right shrink-0">
                <div><p className="text-[9px] text-[var(--muted-foreground)]">D+5</p><RetCell val={s.d5_return} /></div>
                <div><p className="text-[9px] text-[var(--muted-foreground)]">D+10</p><RetCell val={s.d10_return} /></div>
                <div><p className="text-[9px] text-[var(--muted-foreground)]">D+20</p><RetCell val={s.d20_return} /></div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
