"use client";

import { Suspense, useEffect, useState, useCallback, useMemo } from "react";
import Link from "next/link";
import { useSearchParams, useRouter } from "next/navigation";
import {
  api,
  AccumulationSignal,
  AccumulationPerformance,
  AccumulationPerfRow,
  AccumulationHistoryItem,
  PaginatedResponse,
  DayPerf,
} from "@/lib/api";
import { cn } from "@/lib/utils";
import { Tooltip } from "@/components/ui/tooltip";
import {
  ChevronDown,
  ChevronUp,
  ChevronLeft,
  ChevronRight,
  BarChart2,
  Search,
  Filter,
  History,
} from "lucide-react";

export default function ScannerPage() {
  return (
    <Suspense
      fallback={
        <div className="text-center py-12 text-[var(--muted-foreground)]">
          Loading scanner...
        </div>
      }
    >
      <ScannerContent />
    </Suspense>
  );
}

/* ------------------------------------------------------------------ */
/* helpers                                                             */
/* ------------------------------------------------------------------ */

function confBadge(c: string) {
  const map: Record<string, string> = {
    strong: "bg-green-500/20 text-green-400",
    moderate: "bg-yellow-500/20 text-yellow-400",
    watch: "bg-gray-500/20 text-gray-400",
  };
  return (
    <span
      className={cn(
        "px-1.5 py-0.5 rounded text-[10px] font-bold uppercase",
        map[c] ?? "bg-gray-500/20 text-gray-400"
      )}
    >
      {c}
    </span>
  );
}

function spreadColor(pct: number) {
  if (pct < 2) return "text-green-400";
  if (pct < 3) return "text-green-300";
  if (pct < 5) return "text-yellow-400";
  return "text-orange-400";
}

function scoreColor(s: number) {
  if (s >= 60) return "text-green-400";
  if (s >= 50) return "text-yellow-400";
  return "text-[var(--muted-foreground)]";
}

function RetCell({ val }: { val?: number | null }) {
  if (val == null) return <span className="text-[var(--muted-foreground)]">-</span>;
  return (
    <span className={val >= 0 ? "text-green-400" : "text-red-400"}>
      {val >= 0 ? "+" : ""}
      {val.toFixed(1)}%
    </span>
  );
}

/* ------------------------------------------------------------------ */
/* main content                                                        */
/* ------------------------------------------------------------------ */

function ScannerContent() {
  const searchParams = useSearchParams();
  const router = useRouter();

  const [tab, setTab] = useState<"signals" | "performance" | "history">("signals");
  const [data, setData] = useState<
    (PaginatedResponse<AccumulationSignal> & { signal_date: string | null }) | null
  >(null);
  const [dates, setDates] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [showFilters, setShowFilters] = useState(false);

  // Filters — default to strong signals only
  const urlDate = searchParams.get("date") ?? "";
  const [signalDate, setSignalDateState] = useState(urlDate);
  const [confidence, setConfidence] = useState("strong");
  const [aboveAllMa, setAboveAllMa] = useState(false);
  const [freshOnly, setFreshOnly] = useState(false);
  const [minScore, setMinScore] = useState(55);
  const [page, setPage] = useState(1);

  const setSignalDate = (d: string) => {
    setSignalDateState(d);
    const params = new URLSearchParams(searchParams.toString());
    if (d) params.set("date", d);
    else params.delete("date");
    router.replace(`/scanner?${params.toString()}`, { scroll: false });
  };

  // Load dates
  useEffect(() => {
    api.getScannerDates().then((d) => {
      setDates(d);
      if (!signalDate && d.length > 0) setSignalDateState(d[0]);
    });
  }, []);

  // Load signals
  const loadSignals = useCallback(async () => {
    setLoading(true);
    try {
      const result = await api.getScannerSignals({
        date: signalDate || undefined,
        min_score: minScore,
        confidence: confidence || undefined,
        above_all_ma: aboveAllMa || undefined,
        fresh_only: freshOnly || undefined,
        page,
        per_page: 50,
      });
      setData(result);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  }, [signalDate, minScore, confidence, aboveAllMa, freshOnly, page]);

  useEffect(() => {
    if (tab === "signals") loadSignals();
  }, [loadSignals, tab]);

  // Date navigation
  const dateIdx = dates.indexOf(signalDate);
  const goPrev = () => {
    if (dateIdx < dates.length - 1) setSignalDate(dates[dateIdx + 1]);
  };
  const goNext = () => {
    if (dateIdx > 0) setSignalDate(dates[dateIdx - 1]);
  };

  const items = data?.items ?? [];

  // Summary cards
  const totalCount = data?.total ?? 0;
  const strongCount = items.filter((s) => s.confidence === "strong").length;
  const avgSpread =
    items.length > 0
      ? items.reduce((a, b) => a + b.ma_spread_pct, 0) / items.length
      : 0;
  const freshCount = items.filter((s) => s.is_fresh).length;

  return (
    <div className="space-y-4">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold">Accumulation Scanner</h1>
        <p className="text-sm text-[var(--muted-foreground)]">
          Deteksi saham dalam fase konsolidasi ketat sebelum breakout
        </p>
      </div>

      {/* Not a buy signal — 26-year backtest (2026-06) showed buying pre-breakout
          has no durable edge (win5≈41%, ≈random, negative in bad markets). Only
          buying AFTER a confirmed breakout does (win5 52%, +3.3%, durable every
          era) — that's what /signals (Buy) does. This page is a radar only. */}
      <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-sm text-amber-700 dark:text-amber-400">
        ⚠️ Ini radar pemantauan, <b>bukan sinyal beli</b>. Backtest 26 tahun
        menunjukkan membeli saat masih konsolidasi (sebelum breakout) tidak
        punya keunggulan yang tahan lama — win rate-nya setara acak. Entry/TP/SL
        di bawah bersifat informatif saja. Saham di sini akan otomatis muncul
        di halaman <b>Signals</b> begitu benar-benar breakout — beli di sana.
      </div>

      {/* Tabs */}
      <div className="flex gap-2">
        {(
          [
            { key: "signals", icon: <Search size={14} />, label: "Signals" },
            {
              key: "performance",
              icon: <BarChart2 size={14} />,
              label: "Performance",
            },
            {
              key: "history",
              icon: <History size={14} />,
              label: "Riwayat",
            },
          ] as const
        ).map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={cn(
              "flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium transition-colors",
              tab === t.key
                ? "bg-[var(--accent)] text-[var(--accent-foreground)]"
                : "text-[var(--muted-foreground)] hover:bg-[var(--muted)]"
            )}
          >
            {t.icon} {t.label}
          </button>
        ))}
      </div>

      {tab === "signals" ? (
        <>
          {/* Date navigator */}
          <div className="flex items-center gap-2">
            <button
              onClick={goPrev}
              disabled={dateIdx >= dates.length - 1}
              className="p-1.5 rounded-lg bg-[var(--card)] border border-[var(--border)] disabled:opacity-30"
            >
              <ChevronLeft size={16} />
            </button>
            <span className="text-sm font-medium min-w-[100px] text-center">
              {signalDate || "—"}
            </span>
            <button
              onClick={goNext}
              disabled={dateIdx <= 0}
              className="p-1.5 rounded-lg bg-[var(--card)] border border-[var(--border)] disabled:opacity-30"
            >
              <ChevronRight size={16} />
            </button>

            <button
              onClick={() => setShowFilters(!showFilters)}
              className={cn(
                "ml-auto flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm border border-[var(--border)]",
                showFilters
                  ? "bg-[var(--accent)] text-[var(--accent-foreground)]"
                  : "bg-[var(--card)]"
              )}
            >
              <Filter size={14} /> Filters
            </button>
          </div>

          {/* Filters */}
          {showFilters && (
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 p-3 bg-[var(--card)] rounded-xl border border-[var(--border)]">
              <div>
                <label className="text-xs text-[var(--muted-foreground)]">
                  Confidence
                </label>
                <select
                  value={confidence}
                  onChange={(e) => {
                    setConfidence(e.target.value);
                    setPage(1);
                  }}
                  className="w-full mt-1 px-2 py-1.5 bg-[var(--background)] border border-[var(--border)] rounded text-sm"
                >
                  <option value="">All</option>
                  <option value="strong">Strong</option>
                  <option value="moderate">Moderate</option>
                  <option value="watch">Watch</option>
                </select>
              </div>
              <div>
                <label className="text-xs text-[var(--muted-foreground)]">
                  Min Score
                </label>
                <select
                  value={minScore}
                  onChange={(e) => {
                    setMinScore(Number(e.target.value));
                    setPage(1);
                  }}
                  className="w-full mt-1 px-2 py-1.5 bg-[var(--background)] border border-[var(--border)] rounded text-sm"
                >
                  <option value={40}>40+</option>
                  <option value={45}>45+</option>
                  <option value={50}>50+</option>
                  <option value={55}>55+ (Strong)</option>
                </select>
              </div>
              <div className="flex items-end gap-2">
                <label className="flex items-center gap-2 text-sm cursor-pointer">
                  <input
                    type="checkbox"
                    checked={aboveAllMa}
                    onChange={(e) => {
                      setAboveAllMa(e.target.checked);
                      setPage(1);
                    }}
                    className="rounded"
                  />
                  Above All MA
                </label>
              </div>
              <div className="flex items-end gap-2">
                <label className="flex items-center gap-2 text-sm cursor-pointer">
                  <input
                    type="checkbox"
                    checked={freshOnly}
                    onChange={(e) => {
                      setFreshOnly(e.target.checked);
                      setPage(1);
                    }}
                    className="rounded"
                  />
                  Fresh Only
                </label>
              </div>
            </div>
          )}

          {/* Backtest stats banner */}
          <div className="bg-blue-500/10 border border-blue-500/20 rounded-xl px-4 py-2.5 text-xs text-blue-300 flex flex-wrap gap-x-4 gap-y-1 items-center">
            <span className="font-semibold text-blue-200">Backtest Aug–Des 2025</span>
            <span>D+5: WR <strong>46%</strong>, Avg <strong>+2.2%</strong></span>
            <span>D+10: WR <strong>50%</strong>, Avg <strong>+4.7%</strong></span>
            <span>D+20: WR <strong>55%</strong>, Avg <strong>+9.1%</strong></span>
            <span className="text-blue-400">Best: Days≥20 + Score≥55 → D+20 WR <strong>59%</strong></span>
            <span className="text-blue-400/70 ml-auto hidden md:block">Hold 3-4 minggu untuk hasil optimal</span>
          </div>

          {/* Summary cards */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-3">
              <p className="text-xs text-[var(--muted-foreground)]">
                Total Signals
              </p>
              <p className="text-xl font-bold">{totalCount}</p>
            </div>
            <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-3">
              <p className="text-xs text-[var(--muted-foreground)]">Strong</p>
              <p className="text-xl font-bold text-green-400">{strongCount}</p>
            </div>
            <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-3">
              <p className="text-xs text-[var(--muted-foreground)]">
                Avg MA Spread
              </p>
              <p className={cn("text-xl font-bold", spreadColor(avgSpread))}>
                {avgSpread.toFixed(1)}%
              </p>
            </div>
            <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-3">
              <p className="text-xs text-[var(--muted-foreground)]">Fresh</p>
              <p className="text-xl font-bold">{freshCount}</p>
            </div>
          </div>

          {/* Table */}
          {loading ? (
            <div className="text-center py-12 text-[var(--muted-foreground)]">
              Loading...
            </div>
          ) : items.length === 0 ? (
            <div className="text-center py-12 text-[var(--muted-foreground)]">
              No accumulation signals for this date.
            </div>
          ) : (
            <>
              {/* Desktop table */}
              <div className="hidden md:block overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-[var(--border)] text-[var(--muted-foreground)] text-xs">
                      <th className="text-left py-2 px-2">Ticker</th>
                      <th className="text-left py-2 px-2">Name</th>
                      <th className="text-right py-2 px-1">
                        <Tooltip text="Skor akumulasi total (0–75). Semakin tinggi semakin baik. Strong ≥55, Moderate ≥45. Backtest: skor lebih tinggi memberi D+20 win rate lebih baik.">Score</Tooltip>
                      </th>
                      <th className="text-center py-2 px-1">
                        <Tooltip text="Tingkat keyakinan: STRONG (≥55) = pola kuat, layak masuk. MODERATE (≥45) = cukup bagus, pertimbangkan. WATCH (≥40) = pantau, tunggu konfirmasi.">Conf</Tooltip>
                      </th>
                      <th className="text-right py-2 px-1">
                        <Tooltip text="Jarak antara EMA tercepat dan EMA terlambat (EMA3–EMA20) sebagai % harga. 3–5%: optimal, MAs konvergen = siap breakout. &lt;2%: stock mati/illiquid. &gt;10%: terlalu volatile, bukan pola akumulasi.">MA Spread</Tooltip>
                      </th>
                      <th className="text-right py-2 px-1">
                        <Tooltip text="Jarak harga saat ini dari EMA 20 hari sebagai %. Positif = harga di atas MA20 (bullish). Makin dekat ke 0% = harga dekat support = entry lebih aman. Semua sinyal di sini sudah di atas MA20.">vs MA20</Tooltip>
                      </th>
                      <th className="text-right py-2 px-1">
                        <Tooltip text="Average True Range — rata-rata gerak harian sebagai % harga. 2–3%: optimal untuk akumulasi (stock diam mengumpul tenaga). &lt;1%: sangat sepi/illiquid. &gt;5%: terlalu volatile, bukan pola akumulasi yang bersih.">ATR%</Tooltip>
                      </th>
                      <th className="text-right py-2 px-1">
                        <Tooltip text="Volume hari ini dibanding rata-rata 20 hari. 0.5–1.5x: IDEAL — sepi tapi konsisten, tidak ada yang jual besar-besaran. &gt;2x: terlalu ramai. &lt;0.3x: hampir tidak ada transaksi = illiquid.">Vol</Tooltip>
                      </th>
                      <th className="text-right py-2 px-1">
                        <Tooltip text="Jumlah hari berturut-turut stock ada di pola akumulasi ini. INI FAKTOR TERPENTING. 20+ hari: D+20 Win Rate 57.9% (backtest). 30+ hari: maksimal score. Semakin lama konsolidasi, semakin besar potensi breakout.">Days</Tooltip>
                      </th>
                      <th className="text-center py-2 px-1">
                        <Tooltip text="Flag kondisi khusus: NEW = sinyal baru pertama kali muncul. VOL = Volume Divergence: volume naik tapi harga flat = kemungkinan smart money masuk diam-diam. ALL MA = harga di atas semua MA (EMA20/50/100/200). +EOD = juga muncul di buy signal. +LIVE = terdeteksi live signal hari ini.">Flags</Tooltip>
                      </th>
                      <th className="w-6"></th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((s) => (
                      <SignalRow
                        key={s.id}
                        s={s}
                        expanded={expandedId === s.id}
                        onToggle={() =>
                          setExpandedId(expandedId === s.id ? null : s.id)
                        }
                      />
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Mobile cards */}
              <div className="md:hidden space-y-2">
                {items.map((s) => (
                  <MobileCard
                    key={s.id}
                    s={s}
                    expanded={expandedId === s.id}
                    onToggle={() =>
                      setExpandedId(expandedId === s.id ? null : s.id)
                    }
                  />
                ))}
              </div>

              {/* Pagination */}
              {data && data.pages > 1 && (
                <div className="flex items-center justify-center gap-2 pt-2">
                  <button
                    onClick={() => setPage(page - 1)}
                    disabled={page <= 1}
                    className="px-3 py-1 rounded bg-[var(--card)] border border-[var(--border)] text-sm disabled:opacity-30"
                  >
                    Prev
                  </button>
                  <span className="text-sm text-[var(--muted-foreground)]">
                    {page} / {data.pages}
                  </span>
                  <button
                    onClick={() => setPage(page + 1)}
                    disabled={page >= data.pages}
                    className="px-3 py-1 rounded bg-[var(--card)] border border-[var(--border)] text-sm disabled:opacity-30"
                  >
                    Next
                  </button>
                </div>
              )}
            </>
          )}
        </>
      ) : tab === "performance" ? (
        <PerformancePanel />
      ) : (
        <HistoryPanel />
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Desktop table row                                                   */
/* ------------------------------------------------------------------ */

function SignalRow({
  s,
  expanded,
  onToggle,
}: {
  s: AccumulationSignal;
  expanded: boolean;
  onToggle: () => void;
}) {
  return (
    <>
      <tr
        onClick={onToggle}
        className="border-b border-[var(--border)] hover:bg-[var(--muted)] cursor-pointer"
      >
        <td className="py-2 px-2 font-medium">
          <div className="flex items-center gap-1">
            <Link
              href={`/scanner/${s.ticker}`}
              onClick={(e) => e.stopPropagation()}
              className="text-[var(--accent-foreground)] hover:underline"
            >
              {s.ticker}
            </Link>
            <Link
              href={`/chart/${s.ticker}`}
              onClick={(e) => e.stopPropagation()}
              className="text-[var(--muted-foreground)] hover:text-[var(--foreground)] text-[10px]"
              title="View Chart"
            >
              ↗
            </Link>
          </div>
        </td>
        <td className="py-2 px-2 text-[var(--muted-foreground)] truncate max-w-[140px]">
          {s.stock_name}
        </td>
        <td className={cn("py-2 px-1 text-right font-bold", scoreColor(s.total_score))}>
          {s.total_score}
        </td>
        <td className="py-2 px-1 text-center">{confBadge(s.confidence)}</td>
        <td className={cn("py-2 px-1 text-right font-medium", spreadColor(s.ma_spread_pct))}>
          {s.ma_spread_pct.toFixed(1)}%
        </td>
        <td className="py-2 px-1 text-right">
          {s.price_to_ma20_pct >= 0 ? "+" : ""}
          {s.price_to_ma20_pct.toFixed(1)}%
        </td>
        <td className="py-2 px-1 text-right">{s.atr_pct.toFixed(1)}%</td>
        <td className="py-2 px-1 text-right">{s.volume_ratio.toFixed(1)}x</td>
        <td className="py-2 px-1 text-right font-medium">
          {s.consecutive_days}d
        </td>
        <td className="py-2 px-1 text-center">
          <Flags s={s} />
        </td>
        <td className="py-2 px-1">
          {expanded ? (
            <ChevronUp size={14} />
          ) : (
            <ChevronDown size={14} />
          )}
        </td>
      </tr>
      {expanded && (
        <tr>
          <td colSpan={11} className="bg-[var(--muted)] p-3">
            <ExpandedDetail s={s} />
          </td>
        </tr>
      )}
    </>
  );
}

/* ------------------------------------------------------------------ */
/* Flags badges                                                        */
/* ------------------------------------------------------------------ */

function Flags({ s }: { s: AccumulationSignal }) {
  return (
    <div className="flex flex-wrap gap-1 justify-center">
      {s.is_fresh && (
        <span className="px-1 py-0.5 rounded text-[9px] font-bold bg-blue-500/20 text-blue-400">
          NEW
        </span>
      )}
      {s.volume_divergence && (
        <span className="px-1 py-0.5 rounded text-[9px] font-bold bg-purple-500/20 text-purple-400">
          VOL
        </span>
      )}
      {s.above_all_ma && (
        <span className="px-1 py-0.5 rounded text-[9px] font-bold bg-green-500/20 text-green-400">
          ALL MA
        </span>
      )}
      {s.also_eod && (
        <span className="px-1 py-0.5 rounded text-[9px] font-bold bg-orange-500/20 text-orange-400">
          +EOD
        </span>
      )}
      {s.also_live && (
        <span className="px-1 py-0.5 rounded text-[9px] font-bold bg-cyan-500/20 text-cyan-400">
          +LIVE
        </span>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Expanded detail                                                     */
/* ------------------------------------------------------------------ */

function ExpandedDetail({ s }: { s: AccumulationSignal }) {
  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
      <div>
        <p className="text-[var(--muted-foreground)]">Entry (Close)</p>
        <p className="font-bold">Rp {s.entry_price.toLocaleString()}</p>
      </div>
      <div>
        <p className="text-[var(--muted-foreground)]">Stop Loss (bawah MA20)</p>
        <p className="font-bold text-red-400">
          Rp {s.stop_loss.toLocaleString()}
        </p>
      </div>
      <div>
        <p className="text-[var(--muted-foreground)]">Target (+20%)</p>
        <p className="font-bold text-green-400">
          Rp {s.target_1.toLocaleString()}
        </p>
      </div>
      <div>
        <p className="text-[var(--muted-foreground)]">Sector</p>
        <p className="font-medium">{s.sector_name}</p>
      </div>
      <div>
        <p className="text-[var(--muted-foreground)]">MACD</p>
        <p className={s.macd_bullish ? "text-green-400" : "text-red-400"}>
          {s.macd_bullish ? "Bullish" : "Bearish"}
        </p>
      </div>
      <div>
        <p className="text-[var(--muted-foreground)]">Stochastic</p>
        <p className={s.stoch_bullish ? "text-green-400" : "text-red-400"}>
          {s.stoch_bullish ? "Bullish" : "Bearish"}
        </p>
      </div>
      <div>
        <p className="text-[var(--muted-foreground)]">Indicator Score</p>
        <p className="font-medium">{s.indicator_score}/5</p>
      </div>
      <div>
        <p className="text-[var(--muted-foreground)]">Consolidation</p>
        <p className="font-medium">{s.consecutive_days} days</p>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Mobile card                                                         */
/* ------------------------------------------------------------------ */

function MobileCard({
  s,
  expanded,
  onToggle,
}: {
  s: AccumulationSignal;
  expanded: boolean;
  onToggle: () => void;
}) {
  return (
    <div
      className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-3"
      onClick={onToggle}
    >
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Link
            href={`/scanner/${s.ticker}`}
            onClick={(e) => e.stopPropagation()}
            className="font-bold text-[var(--accent-foreground)] hover:underline"
          >
            {s.ticker}
          </Link>
          <Link
            href={`/chart/${s.ticker}`}
            onClick={(e) => e.stopPropagation()}
            className="text-[var(--muted-foreground)] hover:text-[var(--foreground)] text-[10px]"
            title="View Chart"
          >
            ↗
          </Link>
          {confBadge(s.confidence)}
          <Flags s={s} />
        </div>
        <span className={cn("text-lg font-bold", scoreColor(s.total_score))}>
          {s.total_score}
        </span>
      </div>
      <div className="flex items-center gap-3 mt-1 text-xs text-[var(--muted-foreground)]">
        <span className={spreadColor(s.ma_spread_pct)}>
          Spread {s.ma_spread_pct.toFixed(1)}%
        </span>
        <span>ATR {s.atr_pct.toFixed(1)}%</span>
        <span>Vol {s.volume_ratio.toFixed(1)}x</span>
        <span>{s.consecutive_days}d</span>
      </div>
      {expanded && (
        <div className="mt-3 pt-3 border-t border-[var(--border)]">
          <ExpandedDetail s={s} />
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Performance panel — per-date summary, expandable                    */
/* ------------------------------------------------------------------ */

interface DailySummary {
  date: string;
  count: number;
  avgScore: number;
  d5WR: number | null;
  d5Avg: number | null;
  d5Best: number | null;
  d5Worst: number | null;
  d10WR: number | null;
  d10Avg: number | null;
  d20WR: number | null;
  d20Avg: number | null;
  d30WR: number | null;
  d30Avg: number | null;
  signals: AccumulationPerfRow[];
}

function PerformancePanel() {
  const [perf, setPerf] = useState<AccumulationPerformance | null>(null);
  const [loading, setLoading] = useState(true);
  const [perfConfidence, setPerfConfidence] = useState("strong");
  const [expandedDate, setExpandedDate] = useState<string | null>(null);

  // Default: last 90 calendar days
  const defaultStart = useMemo(() => {
    const d = new Date();
    d.setDate(d.getDate() - 90);
    return d.toISOString().split("T")[0];
  }, []);
  const [startDate, setStartDate] = useState(defaultStart);
  const [endDate, setEndDate] = useState("");

  useEffect(() => {
    setLoading(true);
    api
      .getScannerPerformance({
        start_date: startDate || undefined,
        end_date: endDate || undefined,
        confidence: perfConfidence || undefined,
      })
      .then(setPerf)
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [startDate, endDate, perfConfidence]);

  // Group signals by date
  const dailySummaries = useMemo(() => {
    if (!perf || !perf.signals.length) return [];

    const byDate = new Map<string, AccumulationPerfRow[]>();
    for (const s of perf.signals) {
      if (!byDate.has(s.signal_date)) byDate.set(s.signal_date, []);
      byDate.get(s.signal_date)!.push(s);
    }

    const summaries: DailySummary[] = [];
    for (const [dt, rows] of Array.from(byDate)) {
      const avgScore = rows.reduce((a, b) => a + b.score, 0) / rows.length;

      const wr = (rets: number[]) => rets.length > 0 ? (rets.filter((r) => r > 0).length / rets.length) * 100 : null;
      const avg = (rets: number[]) => rets.length > 0 ? rets.reduce((a, b) => a + b, 0) / rets.length : null;
      const best = (rets: number[]) => rets.length > 0 ? Math.max(...rets) : null;
      const worst = (rets: number[]) => rets.length > 0 ? Math.min(...rets) : null;

      const d5Rets = rows.filter((r) => r.d5_return != null).map((r) => r.d5_return!);
      const d10Rets = rows.filter((r) => r.d10_return != null).map((r) => r.d10_return!);
      const d20Rets = rows.filter((r) => r.d20_return != null).map((r) => r.d20_return!);
      const d30Rets = rows.filter((r) => r.d30_return != null).map((r) => r.d30_return!);

      summaries.push({
        date: dt,
        count: rows.length,
        avgScore: Math.round(avgScore),
        d5WR: wr(d5Rets), d5Avg: avg(d5Rets), d5Best: best(d5Rets), d5Worst: worst(d5Rets),
        d10WR: wr(d10Rets), d10Avg: avg(d10Rets),
        d20WR: wr(d20Rets), d20Avg: avg(d20Rets),
        d30WR: wr(d30Rets), d30Avg: avg(d30Rets),
        signals: rows,
      });
    }

    summaries.sort((a, b) => b.date.localeCompare(a.date));
    return summaries;
  }, [perf]);

  if (loading)
    return (
      <div className="text-center py-12 text-[var(--muted-foreground)]">
        Loading performance...
      </div>
    );
  if (!perf)
    return (
      <div className="text-center py-12 text-[var(--muted-foreground)]">
        No data available.
      </div>
    );

  return (
    <div className="space-y-4">
      {/* Date + confidence filter */}
      <div className="flex items-center gap-3 flex-wrap">
        <input
          type="date"
          value={startDate}
          onChange={(e) => setStartDate(e.target.value)}
          className="px-2 py-1.5 bg-[var(--card)] border border-[var(--border)] rounded text-sm"
        />
        <span className="text-[var(--muted-foreground)]">to</span>
        <input
          type="date"
          value={endDate}
          onChange={(e) => setEndDate(e.target.value)}
          className="px-2 py-1.5 bg-[var(--card)] border border-[var(--border)] rounded text-sm"
        />
        <select
          value={perfConfidence}
          onChange={(e) => setPerfConfidence(e.target.value)}
          className="px-2 py-1.5 bg-[var(--card)] border border-[var(--border)] rounded text-sm"
        >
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
          {perf.by_day.map((d) => (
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

          {/* Desktop table */}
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
                {dailySummaries.map((ds) => (
                  <DailyPerfRow
                    key={ds.date}
                    ds={ds}
                    expanded={expandedDate === ds.date}
                    onToggle={() => setExpandedDate(expandedDate === ds.date ? null : ds.date)}
                  />
                ))}
              </tbody>
            </table>
          </div>

          {/* Mobile cards */}
          <div className="md:hidden space-y-2">
            {dailySummaries.map((ds) => (
              <DailyPerfMobileCard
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

/* ------------------------------------------------------------------ */
/* WR cell helper                                                      */
/* ------------------------------------------------------------------ */

function WRCell({ wr }: { wr: number | null }) {
  if (wr == null) return <span className="text-[var(--muted-foreground)]">-</span>;
  return (
    <span className={cn("font-medium", wr >= 50 ? "text-green-400" : "text-red-400")}>
      {wr.toFixed(0)}%
    </span>
  );
}

/* ------------------------------------------------------------------ */
/* Daily performance row (desktop)                                     */
/* ------------------------------------------------------------------ */

function DailyPerfRow({
  ds,
  expanded,
  onToggle,
}: {
  ds: DailySummary;
  expanded: boolean;
  onToggle: () => void;
}) {
  return (
    <>
      <tr
        onClick={onToggle}
        className="border-b border-[var(--border)] hover:bg-[var(--muted)] cursor-pointer"
      >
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
        <td className="py-2 px-1">
          {expanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
        </td>
      </tr>
      {expanded && (
        <tr>
          <td colSpan={14} className="bg-[var(--muted)]/50 p-0">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[var(--border)]/50 text-[var(--muted-foreground)]">
                  <th className="text-left py-1.5 px-3">Ticker</th>
                  <th className="text-right py-1.5 px-2">Score</th>
                  <th className="text-right py-1.5 px-2">Entry</th>
                  <th className="text-right py-1.5 px-2">Spread</th>
                  <th className="text-right py-1.5 px-2">Days</th>
                  <th className="text-right py-1.5 px-2">D+5</th>
                  <th className="text-right py-1.5 px-2">D+10</th>
                  <th className="text-right py-1.5 px-2">D+20</th>
                  <th className="text-right py-1.5 px-2">D+30</th>
                </tr>
              </thead>
              <tbody>
                {ds.signals.map((r, i) => (
                  <tr key={i} className="border-b border-[var(--border)]/30">
                    <td className="py-1.5 px-3 font-medium">
                      <Link href={`/chart/${r.ticker}`} className="text-[var(--accent-foreground)] hover:underline">
                        {r.ticker}
                      </Link>
                    </td>
                    <td className="py-1.5 px-2 text-right font-bold">{r.score}</td>
                    <td className="py-1.5 px-2 text-right">{r.entry_price.toLocaleString()}</td>
                    <td className="py-1.5 px-2 text-right">{r.ma_spread_pct.toFixed(1)}%</td>
                    <td className="py-1.5 px-2 text-right">{r.consecutive_days}d</td>
                    <td className="py-1.5 px-2 text-right"><RetCell val={r.d5_return} /></td>
                    <td className="py-1.5 px-2 text-right"><RetCell val={r.d10_return} /></td>
                    <td className="py-1.5 px-2 text-right"><RetCell val={r.d20_return} /></td>
                    <td className="py-1.5 px-2 text-right"><RetCell val={r.d30_return} /></td>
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

/* ------------------------------------------------------------------ */
/* Daily performance mobile card                                       */
/* ------------------------------------------------------------------ */

function DailyPerfMobileCard({
  ds,
  expanded,
  onToggle,
}: {
  ds: DailySummary;
  expanded: boolean;
  onToggle: () => void;
}) {
  return (
    <div
      className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-3 cursor-pointer"
      onClick={onToggle}
    >
      <div className="flex items-center justify-between">
        <span className="font-medium text-sm">{ds.date}</span>
        <div className="flex items-center gap-2">
          <span className="text-xs text-[var(--muted-foreground)]">{ds.count} signals</span>
          {expanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
        </div>
      </div>
      <div className="flex gap-4 mt-1 text-xs">
        <span className={cn("font-medium", scoreColor(ds.avgScore))}>
          Score {ds.avgScore}
        </span>
        {ds.d5WR != null && (
          <span>D+5 <WRCell wr={ds.d5WR} /></span>
        )}
        {ds.d10WR != null && (
          <span>D+10 <WRCell wr={ds.d10WR} /></span>
        )}
        {ds.d20WR != null && (
          <span>D+20 <WRCell wr={ds.d20WR} /></span>
        )}
      </div>
      {expanded && (
        <div className="mt-3 pt-3 border-t border-[var(--border)] space-y-2">
          {ds.signals.map((r, i) => (
            <div key={i} className="flex items-center justify-between text-xs">
              <div className="flex items-center gap-2">
                <Link href={`/chart/${r.ticker}`} onClick={(e) => e.stopPropagation()} className="font-bold text-[var(--accent-foreground)] hover:underline">
                  {r.ticker}
                </Link>
                <span className="text-[var(--muted-foreground)]">{r.score}</span>
              </div>
              <div className="flex gap-2">
                <RetCell val={r.d5_return} />
                <RetCell val={r.d10_return} />
                <RetCell val={r.d20_return} />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* History panel — past accumulation signals with breakout tracking   */
/* ------------------------------------------------------------------ */

function HistoryPanel() {
  const [items, setItems] = useState<AccumulationHistoryItem[]>([]);
  const [total, setTotal] = useState(0);
  const [pages, setPages] = useState(1);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [tickerFilter, setTickerFilter] = useState("");
  const [tickerInput, setTickerInput] = useState("");

  useEffect(() => {
    setLoading(true);
    api.getAccumulationHistoryList({
      ticker: tickerFilter || undefined,
      page,
      per_page: 50,
    }).then((res) => {
      setItems(res.items);
      setTotal(res.total);
      setPages(res.pages);
    }).catch(console.error).finally(() => setLoading(false));
  }, [tickerFilter, page]);

  const brokeOutCount = items.filter((i) => i.broke_out).length;
  const avgDays = items.filter((i) => i.days_to_breakout != null).length > 0
    ? Math.round(items.filter((i) => i.days_to_breakout != null).reduce((a, b) => a + (b.days_to_breakout ?? 0), 0) / items.filter((i) => i.days_to_breakout != null).length)
    : null;

  return (
    <div className="space-y-4">
      {/* Filter bar */}
      <div className="flex items-center gap-2 flex-wrap">
        <form onSubmit={(e) => { e.preventDefault(); setTickerFilter(tickerInput.toUpperCase()); setPage(1); }} className="flex items-center gap-2">
          <input
            type="text"
            placeholder="Filter ticker..."
            value={tickerInput}
            onChange={(e) => setTickerInput(e.target.value)}
            className="px-2 py-1.5 bg-[var(--card)] border border-[var(--border)] rounded text-sm w-36"
          />
          <button type="submit" className="px-3 py-1.5 bg-[var(--accent)] text-[var(--accent-foreground)] rounded text-sm">
            Cari
          </button>
          {tickerFilter && (
            <button type="button" onClick={() => { setTickerFilter(""); setTickerInput(""); setPage(1); }} className="px-2 py-1.5 text-sm text-[var(--muted-foreground)] hover:text-[var(--foreground)]">
              Reset
            </button>
          )}
        </form>
        <span className="text-xs text-[var(--muted-foreground)] ml-auto">{total} sinyal (60 hari terakhir)</span>
      </div>

      {/* Summary cards */}
      <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
        <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-3">
          <p className="text-xs text-[var(--muted-foreground)]">Total</p>
          <p className="text-xl font-bold">{total}</p>
        </div>
        <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-3">
          <p className="text-xs text-[var(--muted-foreground)]">Breakout (30d)</p>
          <p className="text-xl font-bold text-green-400">{brokeOutCount} <span className="text-sm font-normal text-[var(--muted-foreground)]">/ {items.length}</span></p>
        </div>
        <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-3">
          <p className="text-xs text-[var(--muted-foreground)]">Rata-rata ke Breakout</p>
          <p className="text-xl font-bold">{avgDays != null ? `${avgDays}d` : "-"}</p>
        </div>
      </div>

      {/* Table */}
      {loading ? (
        <div className="text-center py-12 text-[var(--muted-foreground)]">Memuat riwayat...</div>
      ) : items.length === 0 ? (
        <div className="text-center py-12 text-[var(--muted-foreground)]">Tidak ada data riwayat.</div>
      ) : (
        <>
          {/* Desktop table */}
          <div className="hidden md:block overflow-x-auto rounded-xl border border-[var(--border)] bg-[var(--card)]">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--border)] text-[var(--muted-foreground)] text-xs bg-[var(--muted)]/30">
                  <th className="text-left py-2 px-3">Tanggal</th>
                  <th className="text-left py-2 px-2">Ticker</th>
                  <th className="text-right py-2 px-2">Score</th>
                  <th className="text-center py-2 px-2">Conf</th>
                  <th className="text-right py-2 px-2">MA Spread</th>
                  <th className="text-right py-2 px-2">Days</th>
                  <th className="text-center py-2 px-2">Breakout</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.id} className="border-b border-[var(--border)] hover:bg-[var(--muted)]">
                    <td className="py-2 px-3 text-xs text-[var(--muted-foreground)]">{item.signal_date}</td>
                    <td className="py-2 px-2">
                      <div>
                        <Link href={`/scanner/${item.ticker}`} className="font-medium text-[var(--accent-foreground)] hover:underline">
                          {item.ticker}
                        </Link>
                        <Link href={`/chart/${item.ticker}`} className="ml-1 text-[var(--muted-foreground)] hover:text-[var(--foreground)] text-[10px]" title="View Chart">↗</Link>
                        {item.also_eod && (
                          <span className="ml-1 px-1 py-0.5 rounded text-[9px] font-bold bg-orange-500/20 text-orange-400">+EOD</span>
                        )}
                      </div>
                      <div className="text-[10px] text-[var(--muted-foreground)] truncate max-w-[140px]">{item.stock_name}</div>
                    </td>
                    <td className={cn("py-2 px-2 text-right font-bold", scoreColor(item.total_score))}>{item.total_score}</td>
                    <td className="py-2 px-2 text-center">{confBadge(item.confidence)}</td>
                    <td className={cn("py-2 px-2 text-right", spreadColor(item.ma_spread_pct))}>{item.ma_spread_pct.toFixed(1)}%</td>
                    <td className="py-2 px-2 text-right">{item.consecutive_days}d</td>
                    <td className="py-2 px-2 text-center">
                      {item.broke_out ? (
                        <span className="text-green-400 text-xs font-medium">
                          {item.breakout_date} <span className="text-[10px] text-green-300/70">({item.days_to_breakout}h)</span>
                        </span>
                      ) : (
                        <span className="text-[var(--muted-foreground)] text-xs">-</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Mobile cards */}
          <div className="md:hidden space-y-2">
            {items.map((item) => (
              <div key={item.id} className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Link href={`/scanner/${item.ticker}`} className="font-bold text-[var(--accent-foreground)]">{item.ticker}</Link>
                    <Link href={`/chart/${item.ticker}`} className="text-[var(--muted-foreground)] text-[10px]" title="Chart">↗</Link>
                    {confBadge(item.confidence)}
                  </div>
                  <span className={cn("font-bold", scoreColor(item.total_score))}>{item.total_score}</span>
                </div>
                <div className="text-xs text-[var(--muted-foreground)] mt-1">{item.signal_date} · Spread {item.ma_spread_pct.toFixed(1)}% · {item.consecutive_days}d</div>
                {item.broke_out ? (
                  <div className="text-xs text-green-400 mt-1">Breakout: {item.breakout_date} ({item.days_to_breakout} hari)</div>
                ) : (
                  <div className="text-xs text-[var(--muted-foreground)] mt-1">Belum breakout</div>
                )}
              </div>
            ))}
          </div>

          {/* Pagination */}
          {pages > 1 && (
            <div className="flex items-center justify-center gap-2 pt-2">
              <button onClick={() => setPage(page - 1)} disabled={page <= 1} className="px-3 py-1 rounded bg-[var(--card)] border border-[var(--border)] text-sm disabled:opacity-30">
                Prev
              </button>
              <span className="text-sm text-[var(--muted-foreground)]">{page} / {pages}</span>
              <button onClick={() => setPage(page + 1)} disabled={page >= pages} className="px-3 py-1 rounded bg-[var(--card)] border border-[var(--border)] text-sm disabled:opacity-30">
                Next
              </button>
            </div>
          )}
        </>
      )}
      <p className="text-xs text-[var(--muted-foreground)]">
        Menampilkan akumulasi 60 hari terakhir. Breakout = sinyal EOD buy muncul dalam 30 hari setelah akumulasi.
      </p>
    </div>
  );
}
