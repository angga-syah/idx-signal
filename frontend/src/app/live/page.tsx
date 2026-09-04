"use client";

import { useEffect, useState, useCallback, useMemo } from "react";
import Link from "next/link";
import { api, LiveSignalLog, LivePerformanceSummary, LiveSignalPerfRow } from "@/lib/api";
import { formatNumber, cn } from "@/lib/utils";
import { RefreshCw, Zap, Clock, History, ChevronLeft, ChevronRight, ChevronDown, ChevronUp, BarChart2 } from "lucide-react";

const REFRESH_INTERVAL = 60;

const PRICE_PRESETS = [
  { label: "All",    min: 0,     max: Infinity },
  { label: "< 500",  min: 50,    max: 499 },
  { label: "500-2K", min: 500,   max: 2000 },
  { label: "2K-10K", min: 2000,  max: 10000 },
  { label: "> 10K",  min: 10000, max: Infinity },
];
const SCORE_PRESETS = [
  { label: "All",   min: 0,  max: 100 },
  { label: "70-75", min: 70, max: 75  },
  { label: "75-80", min: 75, max: 80  },
  { label: "> 80",  min: 80, max: 100 },
];
const CONF_OPTIONS = ["all", "strong", "moderate", "watch"] as const;

// ── Helpers ────────────────────────────────────────────────────────────────
function MarketBadge({ status, lastUpdated }: { status: string; lastUpdated: string | null }) {
  const [marketOpen, setMarketOpen] = useState(false);
  const [timeStr, setTimeStr] = useState("");
  useEffect(() => {
    const check = () => {
      // Use WIB (Asia/Jakarta, UTC+7) for market hours check
      const wib = new Date(new Date().toLocaleString("en-US", { timeZone: "Asia/Jakarta" }));
      const h = wib.getHours(), m = wib.getMinutes(), d = wib.getDay();
      setMarketOpen(d >= 1 && d <= 5 && (h > 9 || (h === 9 && m >= 0)) && (h < 16 || (h === 16 && m <= 15)));
    };
    check();
    const t = setInterval(check, 30000);
    return () => clearInterval(t);
  }, []);
  useEffect(() => {
    if (!lastUpdated) return;
    setTimeStr(new Date(lastUpdated).toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" }));
  }, [lastUpdated]);
  return (
    <div className="flex items-center gap-2 flex-wrap">
      <span className={cn(
        "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium",
        marketOpen
          ? "bg-green-500/20 text-green-400 border border-green-500/30"
          : "bg-zinc-500/20 text-zinc-400 border border-zinc-500/30"
      )}>
        <span className={cn("w-1.5 h-1.5 rounded-full", marketOpen ? "bg-green-400 animate-pulse" : "bg-zinc-500")} />
        {marketOpen ? "MARKET OPEN" : "MARKET CLOSED"}
      </span>
      {status === "scanning" && (
        <span className="text-xs text-yellow-400 flex items-center gap-1">
          <RefreshCw size={12} className="animate-spin" /> Scanning...
        </span>
      )}
      {timeStr && (
        <span className="text-xs text-[var(--muted-foreground)] flex items-center gap-1">
          <Clock size={12} /> {timeStr}
        </span>
      )}
    </div>
  );
}

function ConfBadge({ conf }: { conf: string }) {
  const s =
    conf === "strong"   ? "bg-green-500/20 text-green-400" :
    conf === "moderate" ? "bg-yellow-500/20 text-yellow-400" :
    conf === "watch"    ? "bg-blue-500/20 text-blue-400" :
    "bg-zinc-500/20 text-zinc-400";
  return <span className={cn("px-1.5 py-0.5 rounded text-[10px] font-medium whitespace-nowrap", s)}>{conf}</span>;
}

function FilterBar({
  priceIdx, setPriceIdx, scoreIdx, setScoreIdx, conf, setConf,
}: {
  priceIdx: number; setPriceIdx: (i: number) => void;
  scoreIdx: number; setScoreIdx: (i: number) => void;
  conf: string; setConf: (c: string) => void;
}) {
  const btn = (active: boolean) => cn(
    "px-2.5 py-1 rounded text-xs font-medium border transition-colors",
    active
      ? "bg-[var(--accent-foreground)] text-black border-[var(--accent-foreground)]"
      : "bg-[var(--card)] border-[var(--border)] text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
  );
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-2 text-xs">
      <div className="flex items-center gap-1.5">
        <span className="text-[var(--muted-foreground)]">Harga:</span>
        {PRICE_PRESETS.map((p, i) => <button key={p.label} className={btn(priceIdx === i)} onClick={() => setPriceIdx(i)}>{p.label}</button>)}
      </div>
      <div className="flex items-center gap-1.5">
        <span className="text-[var(--muted-foreground)]">Score:</span>
        {SCORE_PRESETS.map((p, i) => <button key={p.label} className={btn(scoreIdx === i)} onClick={() => setScoreIdx(i)}>{p.label}</button>)}
      </div>
      <div className="flex items-center gap-1.5">
        <span className="text-[var(--muted-foreground)]">Conf:</span>
        {CONF_OPTIONS.map(c => <button key={c} className={btn(conf === c)} onClick={() => setConf(c)}>{c === "all" ? "All" : c}</button>)}
      </div>
    </div>
  );
}

// ── First → Last value display ─────────────────────────────────────────────
function Delta({ first, last, format, colorFn }: {
  first: number; last: number;
  format: (v: number) => string;
  colorFn?: (v: number) => string;
}) {
  const same = Math.abs(first - last) < 0.001;
  if (same) {
    return <span className={cn("tabular-nums", colorFn?.(last))}>{format(last)}</span>;
  }
  return (
    <span className="tabular-nums text-xs">
      <span className="text-[var(--muted-foreground)]">{format(first)}</span>
      <span className="text-[var(--muted-foreground)] mx-0.5">→</span>
      <span className={colorFn?.(last)}>{format(last)}</span>
    </span>
  );
}

// ── Main grouped table (shared for Live Now + History) ──────────────────────
function TickerGroupTable({
  data, latestScanAt, priceIdx = 0, scoreIdx = 0, confFilter = "all",
}: {
  data: LiveSignalLog[];
  latestScanAt: string;
  priceIdx?: number;
  scoreIdx?: number;
  confFilter?: string;
}) {
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [timeMap, setTimeMap] = useState<Record<string, string>>({});

  useEffect(() => {
    const m: Record<string, string> = {};
    data.forEach(r => {
      if (!m[r.scanned_at]) {
        m[r.scanned_at] = new Date(r.scanned_at).toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" });
      }
    });
    setTimeMap(m);
  }, [data]);

  const toggle = (ticker: string) =>
    setExpanded(prev => { const s = new Set(prev); s.has(ticker) ? s.delete(ticker) : s.add(ticker); return s; });

  const byTicker = new Map<string, LiveSignalLog[]>();
  data.forEach(r => { if (!byTicker.has(r.ticker)) byTicker.set(r.ticker, []); byTicker.get(r.ticker)!.push(r); });

  const pPreset = PRICE_PRESETS[priceIdx];
  const sPreset = SCORE_PRESETS[scoreIdx];

  const filtered = Array.from(byTicker.entries()).filter(([, rows]) => {
    const last = rows[rows.length - 1];
    const maxScore = Math.max(...rows.map(r => r.total_score));
    if (last.close < pPreset.min || last.close > pPreset.max) return false;
    if (maxScore < sPreset.min || maxScore > sPreset.max) return false;
    if (confFilter !== "all" && last.confidence !== confFilter) return false;
    return true;
  });

  filtered.sort((a, b) =>
    Math.max(...b[1].map(r => r.total_score)) - Math.max(...a[1].map(r => r.total_score))
  );

  if (filtered.length === 0) {
    return <div className="text-center py-12 text-[var(--muted-foreground)] text-sm">Tidak ada sinyal yang cocok.</div>;
  }

  // Split in half: left = top half (highest scores), right = bottom half
  const mid = Math.ceil(filtered.length / 2);
  const leftItems  = filtered.slice(0, mid);
  const rightItems = filtered.slice(mid);

  const renderTbody = ([ticker, rows]: [string, LiveSignalLog[]]) => {
    const isExpanded = expanded.has(ticker);
    const first = rows[0];
    const last  = rows[rows.length - 1];
    const inLatest = latestScanAt !== "" && last.scanned_at === latestScanAt;
    const isNew = first.is_new;

    return (
      <tbody key={ticker} className={cn(
        "border-b border-[var(--border)] last:border-0",
        inLatest ? "bg-green-500/[0.04]" : ""
      )}>
        {/* ── Ticker header row ─────────────────────────────── */}
        <tr
          onClick={() => toggle(ticker)}
          className={cn("cursor-pointer transition-colors",
            inLatest ? "hover:bg-green-500/10" : "hover:bg-[var(--muted)]"
          )}
        >
          {/* dot */}
          <td className="pl-2 py-2.5">
            <span className={cn("block w-1.5 h-1.5 rounded-full",
              inLatest ? "bg-green-400 animate-pulse" : "bg-[var(--border)]")} />
          </td>
          {/* zap */}
          <td className="py-2.5">
            {isNew && <Zap size={10} className="text-yellow-400" />}
          </td>
          {/* ticker */}
          <td className="py-2.5">
            <Link href={`/chart/${ticker}`} onClick={e => e.stopPropagation()}
              className="font-bold text-[var(--accent-foreground)] hover:underline text-xs">
              {ticker}
            </Link>
          </td>
          {/* name — fixed width, truncated */}
          <td className="py-2.5 pr-2 text-[11px] text-[var(--muted-foreground)] truncate">
            {first.name}
          </td>
          {/* score — latest only */}
          <td className="py-2.5 text-right font-bold text-yellow-400 text-xs tabular-nums">
            {Math.round(last.total_score)}
          </td>
          {/* change — latest only */}
          <td className={cn("py-2.5 pr-1 text-right font-semibold text-xs tabular-nums",
            last.change_pct >= 0 ? "text-green-400" : "text-red-400")}>
            {last.change_pct >= 0 ? "+" : ""}{last.change_pct.toFixed(2)}%
          </td>
          {/* price — latest only */}
          <td className="py-2.5 pr-1 text-right text-xs tabular-nums text-[var(--foreground)]">
            {formatNumber(last.close)}
          </td>
          {/* conf */}
          <td className="py-2.5 text-center"><ConfBadge conf={last.confidence} /></td>
          {/* Nx */}
          <td className="py-2.5 text-right text-[11px] text-[var(--muted-foreground)] tabular-nums pr-1">
            {rows.length}x
          </td>
          {/* chevron */}
          <td className="py-2.5 pr-2 text-right text-[var(--muted-foreground)]">
            {isExpanded ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
          </td>
        </tr>

        {/* ── Expanded sub-header ───────────────────────────── */}
        {isExpanded && (
          <tr className="bg-[var(--muted)]/20 border-t border-[var(--border)]/50">
            <td colSpan={3} />
            <td className="px-2 py-1 text-[10px] text-[var(--muted-foreground)]">Jam</td>
            <td className="py-1 text-[10px] text-[var(--muted-foreground)] text-right">Scr</td>
            <td className="pr-1 py-1 text-[10px] text-[var(--muted-foreground)] text-right">Chg</td>
            <td className="pr-1 py-1 text-[10px] text-[var(--muted-foreground)] text-right">Harga</td>
            <td className="py-1 text-[10px] text-[var(--muted-foreground)] text-center">Conf</td>
            <td colSpan={2} className="pr-2 py-1 text-[10px] text-[var(--muted-foreground)] text-right">SL · TP</td>
          </tr>
        )}

        {/* ── Per-scan sub-rows ─────────────────────────────── */}
        {isExpanded && rows.map(row => (
          <tr key={row.id} className={cn(
            "border-t border-[var(--border)]/30",
            row.scanned_at === latestScanAt ? "bg-green-500/[0.06]" : "bg-[var(--muted)]/10"
          )}>
            <td colSpan={3} />
            <td className="px-2 py-1.5 text-[11px] text-[var(--muted-foreground)] whitespace-nowrap">
              {timeMap[row.scanned_at] ?? "–"}
            </td>
            <td className="py-1.5 text-[11px] text-right font-bold text-yellow-400 tabular-nums">
              {Math.round(row.total_score)}
            </td>
            <td className={cn("pr-1 py-1.5 text-[11px] text-right font-medium tabular-nums",
              row.change_pct >= 0 ? "text-green-400" : "text-red-400")}>
              {row.change_pct >= 0 ? "+" : ""}{row.change_pct.toFixed(2)}%
            </td>
            <td className="pr-1 py-1.5 text-[11px] text-right tabular-nums">
              {formatNumber(row.close)}
            </td>
            <td className="py-1.5 text-center"><ConfBadge conf={row.confidence} /></td>
            <td colSpan={2} className="pr-2 py-1.5 text-[11px] text-right tabular-nums">
              <span className="text-red-400">{formatNumber(row.stop_loss)}</span>
              <span className="text-[var(--muted-foreground)] mx-1">·</span>
              <span className="text-green-400">{formatNumber(row.target_1)}</span>
            </td>
          </tr>
        ))}
      </tbody>
    );
  };

  const tableEl = (items: typeof filtered) => (
    <div className="rounded-xl border border-[var(--border)] overflow-hidden bg-[var(--card)] min-w-0">
      <table className="w-full text-xs" style={{ tableLayout: "fixed", fontVariantNumeric: "tabular-nums" }}>
        {/*
          ALL columns fixed — tidak ada <col/> auto agar tidak ada gap antara name dan score.
          Total ~450px, muat di setengah layar laptop (≥560px per kolom).
        */}
        <colgroup>
          <col style={{ width: "16px" }} />  {/* dot */}
          <col style={{ width: "13px" }} />  {/* zap */}
          <col style={{ width: "48px" }} />  {/* ticker */}
          <col style={{ width: "88px" }} />  {/* name — fixed! */}
          <col style={{ width: "40px" }} />  {/* score */}
          <col style={{ width: "68px" }} />  {/* change */}
          <col style={{ width: "68px" }} />  {/* price */}
          <col style={{ width: "62px" }} />  {/* conf */}
          <col style={{ width: "24px" }} />  {/* Nx */}
          <col style={{ width: "18px" }} />  {/* chevron */}
        </colgroup>
        {items.map(renderTbody)}
      </table>
    </div>
  );

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-2">
      {tableEl(leftItems)}
      {rightItems.length > 0 && tableEl(rightItems)}
    </div>
  );
}

// ── Return cell helper ────────────────────────────────────────────────────
function RetCell({ ret }: { ret?: number | null }) {
  if (ret == null) return <span className="text-[var(--muted-foreground)]">–</span>;
  return (
    <span className={cn("font-medium", ret > 0 ? "text-green-400" : ret < 0 ? "text-red-400" : "text-[var(--muted-foreground)]")}>
      {ret > 0 ? "+" : ""}{ret.toFixed(2)}%
    </span>
  );
}

// ── Performance panel — per-date summary, expandable ─────────────────────
interface LiveDailySummary {
  date: string;
  count: number;
  avgScore: number;
  d1WR: number | null;
  d1Avg: number | null;
  d3WR: number | null;
  d3Avg: number | null;
  d5WR: number | null;
  d5Avg: number | null;
  signals: LiveSignalPerfRow[];
}

function LiveWRCell({ wr }: { wr: number | null }) {
  if (wr == null) return <span className="text-[var(--muted-foreground)]">-</span>;
  return (
    <span className={cn("font-medium", wr >= 50 ? "text-green-400" : "text-red-400")}>
      {wr.toFixed(0)}%
    </span>
  );
}

function LiveRetAvg({ val }: { val: number | null }) {
  if (val == null) return <span className="text-[var(--muted-foreground)]">-</span>;
  return (
    <span className={val >= 0 ? "text-green-400" : "text-red-400"}>
      {val >= 0 ? "+" : ""}{val.toFixed(1)}%
    </span>
  );
}

function LivePerformancePanel() {
  const [perf, setPerf] = useState<LivePerformanceSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [expandedDate, setExpandedDate] = useState<string | null>(null);

  // Default: last ~90 calendar days (~60 trading days)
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
        const data = await api.getLivePerformance({
          start_date: startDate || undefined,
          end_date: endDate || undefined,
        });
        setPerf(data);
      } catch (e) { console.error(e); }
      finally { setLoading(false); }
    }
    load();
  }, [startDate, endDate]);

  // Group signals by date
  const dailySummaries = useMemo(() => {
    if (!perf || !perf.signals.length) return [];

    const byDate = new Map<string, LiveSignalPerfRow[]>();
    for (const s of perf.signals) {
      if (!byDate.has(s.signal_date)) byDate.set(s.signal_date, []);
      byDate.get(s.signal_date)!.push(s);
    }

    const summaries: LiveDailySummary[] = [];
    for (const [dt, rows] of Array.from(byDate)) {
      const avgScore = rows.reduce((a, b) => a + b.score, 0) / rows.length;
      const d1Rets = rows.filter(r => r.d1_return != null).map(r => r.d1_return!);
      const d3Rets = rows.filter(r => r.d3_return != null).map(r => r.d3_return!);
      const d5Rets = rows.filter(r => r.d5_return != null).map(r => r.d5_return!);

      summaries.push({
        date: dt,
        count: rows.length,
        avgScore: Math.round(avgScore),
        d1WR: d1Rets.length > 0 ? (d1Rets.filter(r => r > 0).length / d1Rets.length) * 100 : null,
        d1Avg: d1Rets.length > 0 ? d1Rets.reduce((a, b) => a + b, 0) / d1Rets.length : null,
        d3WR: d3Rets.length > 0 ? (d3Rets.filter(r => r > 0).length / d3Rets.length) * 100 : null,
        d3Avg: d3Rets.length > 0 ? d3Rets.reduce((a, b) => a + b, 0) / d3Rets.length : null,
        d5WR: d5Rets.length > 0 ? (d5Rets.filter(r => r > 0).length / d5Rets.length) * 100 : null,
        d5Avg: d5Rets.length > 0 ? d5Rets.reduce((a, b) => a + b, 0) / d5Rets.length : null,
        signals: rows,
      });
    }

    summaries.sort((a, b) => b.date.localeCompare(a.date));
    return summaries;
  }, [perf]);

  return (
    <div className="space-y-4">
      {/* Date range filter */}
      <div className="flex items-center gap-3 flex-wrap">
        <input type="date" value={startDate} onChange={e => setStartDate(e.target.value)}
          className="px-2 py-1.5 bg-[var(--card)] border border-[var(--border)] rounded text-sm focus:outline-none" />
        <span className="text-[var(--muted-foreground)]">to</span>
        <input type="date" value={endDate} onChange={e => setEndDate(e.target.value)}
          className="px-2 py-1.5 bg-[var(--card)] border border-[var(--border)] rounded text-sm focus:outline-none" />
      </div>

      {loading ? (
        <div className="text-center py-12 text-[var(--muted-foreground)]">Loading...</div>
      ) : !perf || perf.total_signals === 0 ? (
        <div className="text-center py-12 text-[var(--muted-foreground)]">
          <p>Belum ada data performa.</p>
          <p className="text-xs mt-1">Data muncul setelah sinyal berumur D+1.</p>
        </div>
      ) : (
        <>
          {/* Summary cards */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-3">
              <p className="text-xs text-[var(--muted-foreground)]">Total Sinyal</p>
              <p className="text-xl font-bold">{perf.total_signals.toLocaleString()}</p>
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
                      <th className="text-right py-2 px-2">Signals</th>
                      <th className="text-right py-2 px-2">Avg Score</th>
                      <th className="text-right py-2 px-2">D+1 WR</th>
                      <th className="text-right py-2 px-2">D+1 Avg</th>
                      <th className="text-right py-2 px-2">D+3 WR</th>
                      <th className="text-right py-2 px-2">D+3 Avg</th>
                      <th className="text-right py-2 px-2">D+5 WR</th>
                      <th className="text-right py-2 px-2">D+5 Avg</th>
                      <th className="w-6"></th>
                    </tr>
                  </thead>
                  <tbody>
                    {dailySummaries.map(ds => (
                      <LiveDailyPerfRow key={ds.date} ds={ds}
                        expanded={expandedDate === ds.date}
                        onToggle={() => setExpandedDate(expandedDate === ds.date ? null : ds.date)} />
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Mobile */}
              <div className="md:hidden space-y-2">
                {dailySummaries.map(ds => (
                  <div key={ds.date}
                    className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-3 cursor-pointer"
                    onClick={() => setExpandedDate(expandedDate === ds.date ? null : ds.date)}>
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-sm">{ds.date}</span>
                      <div className="flex items-center gap-2">
                        <span className="text-xs text-[var(--muted-foreground)]">{ds.count} signals</span>
                        {expandedDate === ds.date ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                      </div>
                    </div>
                    <div className="flex gap-3 mt-1 text-xs">
                      <span className="text-yellow-400 font-medium">Score {ds.avgScore}</span>
                      {ds.d1WR != null && <span>D+1 <LiveWRCell wr={ds.d1WR} /></span>}
                      {ds.d3WR != null && <span>D+3 <LiveWRCell wr={ds.d3WR} /></span>}
                      {ds.d5WR != null && <span>D+5 <LiveWRCell wr={ds.d5WR} /></span>}
                    </div>
                    {expandedDate === ds.date && (
                      <div className="mt-3 pt-3 border-t border-[var(--border)] space-y-2">
                        {ds.signals.map((s, i) => (
                          <div key={i} className="flex items-center justify-between text-xs">
                            <div className="flex items-center gap-2">
                              <Link href={`/chart/${s.ticker}`} onClick={e => e.stopPropagation()}
                                className="font-bold text-[var(--accent-foreground)] hover:underline">{s.ticker}</Link>
                              <span className="text-[var(--muted-foreground)]">{Math.round(s.score)}</span>
                              <ConfBadge conf={s.confidence} />
                            </div>
                            <div className="flex gap-2">
                              <RetCell ret={s.d1_return} />
                              <RetCell ret={s.d3_return} />
                              <RetCell ret={s.d5_return} />
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          <p className="text-xs text-[var(--muted-foreground)]">
            Entry = harga close pertama kali sinyal terdeteksi. D+N = return setelah N hari trading. Klik tanggal untuk detail.
          </p>
        </>
      )}
    </div>
  );
}

function LiveDailyPerfRow({ ds, expanded, onToggle }: {
  ds: LiveDailySummary; expanded: boolean; onToggle: () => void;
}) {
  return (
    <>
      <tr onClick={onToggle} className="border-b border-[var(--border)] hover:bg-[var(--muted)] cursor-pointer">
        <td className="py-2 px-3 font-medium">{ds.date}</td>
        <td className="py-2 px-2 text-right">{ds.count}</td>
        <td className="py-2 px-2 text-right font-bold text-yellow-400">{ds.avgScore}</td>
        <td className="py-2 px-2 text-right"><LiveWRCell wr={ds.d1WR} /></td>
        <td className="py-2 px-2 text-right"><LiveRetAvg val={ds.d1Avg} /></td>
        <td className="py-2 px-2 text-right"><LiveWRCell wr={ds.d3WR} /></td>
        <td className="py-2 px-2 text-right"><LiveRetAvg val={ds.d3Avg} /></td>
        <td className="py-2 px-2 text-right"><LiveWRCell wr={ds.d5WR} /></td>
        <td className="py-2 px-2 text-right"><LiveRetAvg val={ds.d5Avg} /></td>
        <td className="py-2 px-1">
          {expanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
        </td>
      </tr>
      {expanded && (
        <tr>
          <td colSpan={10} className="bg-[var(--muted)]/50 p-0">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[var(--border)]/50 text-[var(--muted-foreground)]">
                  <th className="text-left py-1.5 px-3">Ticker</th>
                  <th className="text-left py-1.5 px-2">Nama</th>
                  <th className="text-right py-1.5 px-2">Score</th>
                  <th className="text-center py-1.5 px-2">Conf</th>
                  <th className="text-right py-1.5 px-2">Entry</th>
                  <th className="text-right py-1.5 px-2">D+1</th>
                  <th className="text-right py-1.5 px-2">D+3</th>
                  <th className="text-right py-1.5 px-2">D+5</th>
                </tr>
              </thead>
              <tbody>
                {ds.signals.map((s, i) => (
                  <tr key={i} className="border-b border-[var(--border)]/30">
                    <td className="py-1.5 px-3 font-medium">
                      <Link href={`/chart/${s.ticker}`} className="text-[var(--accent-foreground)] hover:underline">{s.ticker}</Link>
                    </td>
                    <td className="py-1.5 px-2 text-[var(--muted-foreground)] truncate max-w-[120px]">{s.name}</td>
                    <td className="py-1.5 px-2 text-right font-bold text-yellow-400">{Math.round(s.score)}</td>
                    <td className="py-1.5 px-2 text-center"><ConfBadge conf={s.confidence} /></td>
                    <td className="py-1.5 px-2 text-right">{formatNumber(s.entry_price)}</td>
                    <td className="py-1.5 px-2 text-right"><RetCell ret={s.d1_return} /></td>
                    <td className="py-1.5 px-2 text-right"><RetCell ret={s.d3_return} /></td>
                    <td className="py-1.5 px-2 text-right"><RetCell ret={s.d5_return} /></td>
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


// ── Main page ──────────────────────────────────────────────────────────────
export default function LivePage() {
  const [tab, setTab] = useState<"live" | "history" | "performance">("live");

  const [meta, setMeta] = useState<{
    last_updated: string | null; status: string; scanned: number; candidates: number;
  } | null>(null);
  const [todayData, setTodayData] = useState<LiveSignalLog[]>([]);

  const [historyDate, setHistoryDate] = useState(() => {
    const d = new Date(); d.setDate(d.getDate() - 1);
    return d.toISOString().split("T")[0];
  });
  const [historyData, setHistoryData] = useState<LiveSignalLog[]>([]);

  const [priceIdx, setPriceIdx] = useState(0);
  const [scoreIdx, setScoreIdx] = useState(0);
  const [confFilter, setConfFilter] = useState("all");

  const [countdown, setCountdown] = useState(REFRESH_INTERVAL);
  const [loading, setLoading] = useState(true);

  // Use WIB date to avoid showing yesterday's data for users in UTC+7 timezone
  const today = new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Jakarta" });

  const loadToday = useCallback(async () => {
    try {
      const [metaRes, histRes] = await Promise.all([
        api.getLiveSignals(),
        api.getLiveHistory({ date: today }),
      ]);
      setMeta({ last_updated: metaRes.last_updated, status: metaRes.status, scanned: metaRes.scanned, candidates: metaRes.candidates });
      setTodayData(histRes.history);
    } catch (e) { console.error(e); }
    finally { setLoading(false); setCountdown(REFRESH_INTERVAL); }
  }, [today]);

  const loadHistory = useCallback(async (date: string) => {
    try {
      const res = await api.getLiveHistory({ date });
      setHistoryData(res.history);
    } catch (e) { console.error(e); }
  }, []);

  useEffect(() => {
    loadToday();
    const t = setInterval(loadToday, REFRESH_INTERVAL * 1000);
    return () => clearInterval(t);
  }, [loadToday]);

  useEffect(() => { loadHistory(historyDate); }, [historyDate, loadHistory]);

  useEffect(() => {
    const tick = setInterval(() => setCountdown(c => (c > 0 ? c - 1 : REFRESH_INTERVAL)), 1000);
    return () => clearInterval(tick);
  }, []);

  const latestScanAt = todayData.reduce((max, r) => r.scanned_at > max ? r.scanned_at : max, "");
  const latestScanCount = todayData.filter(r => r.scanned_at === latestScanAt).length;
  const uniqueToday = new Set(todayData.map(r => r.ticker)).size;
  const uniqueHistory = new Set(historyData.map(r => r.ticker)).size;

  const navDay = (base: string, delta: number) => {
    const d = new Date(base); d.setDate(d.getDate() + delta);
    const next = d.toISOString().split("T")[0];
    if (next <= today) setHistoryDate(next);
  };

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-2">
          <Zap size={20} className="text-yellow-400" />
          <h1 className="text-xl md:text-2xl font-bold">Live Signals</h1>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <MarketBadge status={meta?.status ?? "idle"} lastUpdated={meta?.last_updated ?? null} />
          <button onClick={loadToday} className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-[var(--card)] border border-[var(--border)] text-xs hover:bg-[var(--muted)]">
            <RefreshCw size={12} /> Refresh ({countdown}s)
          </button>
        </div>
      </div>

      {/* Stats */}
      {meta && (
        <div className="flex gap-4 text-xs text-[var(--muted-foreground)] flex-wrap">
          <span>Scanned: <b className="text-[var(--foreground)]">{meta.scanned}</b></span>
          <span>Candidates: <b className="text-[var(--foreground)]">{meta.candidates}</b></span>
          <span>Scan terakhir: <b className="text-green-400">{latestScanCount} sinyal</b></span>
          <span>Hari ini: <b className="text-yellow-400">{uniqueToday} ticker</b> · {todayData.length} penampakan</span>
        </div>
      )}

      {/* Tabs */}
      <div className="flex gap-1 border-b border-[var(--border)]">
        {[
          { key: "live" as const, icon: <Zap size={14} />, label: "Live Now", count: uniqueToday, countCls: "bg-yellow-500/20 text-yellow-400" },
          { key: "history" as const, icon: <History size={14} />, label: "History", count: uniqueHistory, countCls: "bg-[var(--muted)] text-[var(--muted-foreground)]" },
          { key: "performance" as const, icon: <BarChart2 size={14} />, label: "Performance", count: 0, countCls: "" },
        ].map(({ key, icon, label, count, countCls }) => (
          <button key={key} onClick={() => setTab(key)} className={cn(
            "flex items-center gap-1.5 px-4 py-2 text-sm font-medium border-b-2 -mb-px transition-colors",
            tab === key ? "border-[var(--accent-foreground)] text-[var(--accent-foreground)]" : "border-transparent text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
          )}>
            {icon} {label}
            {count > 0 && <span className={cn("px-1.5 py-0.5 rounded-full text-[10px] font-bold", countCls)}>{count}</span>}
          </button>
        ))}
      </div>

      {/* Content */}
      {tab === "performance" ? (
        <LivePerformancePanel />
      ) : loading ? (
        <div className="text-center py-16 text-[var(--muted-foreground)]">Loading...</div>
      ) : tab === "live" ? (
        <div className="space-y-3">
          <FilterBar priceIdx={priceIdx} setPriceIdx={setPriceIdx} scoreIdx={scoreIdx} setScoreIdx={setScoreIdx} conf={confFilter} setConf={setConfFilter} />
          {todayData.length === 0 ? (
            <div className="text-center py-16 space-y-2">
              <p className="text-[var(--muted-foreground)]">Belum ada sinyal hari ini.</p>
              <p className="text-xs text-[var(--muted-foreground)]">Scan otomatis tiap 5 menit saat market buka (09:00–16:15 WIB).</p>
            </div>
          ) : (
            <TickerGroupTable data={todayData} latestScanAt={latestScanAt} priceIdx={priceIdx} scoreIdx={scoreIdx} confFilter={confFilter} />
          )}
        </div>
      ) : (
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <button onClick={() => navDay(historyDate, -1)} className="p-1.5 rounded-lg bg-[var(--card)] border border-[var(--border)] hover:bg-[var(--muted)]">
              <ChevronLeft size={14} />
            </button>
            <input type="date" value={historyDate} max={today}
              onChange={e => setHistoryDate(e.target.value)}
              className="px-3 py-1.5 rounded-lg bg-[var(--card)] border border-[var(--border)] text-sm text-[var(--foreground)] focus:outline-none focus:border-[var(--accent-foreground)]"
            />
            <button onClick={() => navDay(historyDate, 1)} className="p-1.5 rounded-lg bg-[var(--card)] border border-[var(--border)] hover:bg-[var(--muted)]">
              <ChevronRight size={14} />
            </button>
            {uniqueHistory > 0 && (
              <span className="text-xs text-[var(--muted-foreground)]">
                {uniqueHistory} ticker · {historyData.length} penampakan
              </span>
            )}
          </div>
          <TickerGroupTable data={historyData} latestScanAt="" />
        </div>
      )}
    </div>
  );
}
