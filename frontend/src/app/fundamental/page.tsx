"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { api, FundamentalStock, Sector } from "@/lib/api";
import { cn } from "@/lib/utils";

const GRADE_COLORS: Record<string, string> = {
  Excellent: "bg-emerald-500/20 text-emerald-400 border border-emerald-500/30",
  Good:      "bg-blue-500/20 text-blue-400 border border-blue-500/30",
  Fair:      "bg-yellow-500/20 text-yellow-400 border border-yellow-500/30",
  Poor:      "bg-red-500/20 text-red-400 border border-red-500/30",
};

function fmt(v: number | null | undefined, dec = 1): string {
  if (v == null) return "–";
  return v.toFixed(dec);
}

function pctColor(v: number | null | undefined): string {
  if (v == null) return "text-[var(--muted-foreground)]";
  return v > 0 ? "text-emerald-400" : v < 0 ? "text-red-400" : "text-[var(--muted-foreground)]";
}

function metricColor(v: number | null | undefined, greenBelow?: number, redAbove?: number): string {
  if (v == null) return "text-[var(--muted-foreground)]";
  if (greenBelow !== undefined && v < greenBelow) return "text-emerald-400";
  if (redAbove !== undefined && v > redAbove) return "text-red-400";
  return "text-[var(--foreground)]";
}

function fmtCap(v: number | null | undefined): string {
  if (v == null) return "–";
  if (v >= 1e12) return `${(v / 1e12).toFixed(1)}T`;
  if (v >= 1e9)  return `${(v / 1e9).toFixed(1)}B`;
  if (v >= 1e6)  return `${(v / 1e6).toFixed(1)}M`;
  return `${v}`;
}

type SortKey =
  | "fund_score" | "ticker" | "per" | "pbv"
  | "dividend_yield" | "roe" | "piotroski_score"
  | "revenue_growth" | "earnings_growth" | "market_cap";

export default function FundamentalPage() {
  const [items, setItems]       = useState<FundamentalStock[]>([]);
  const [total, setTotal]       = useState(0);
  const [pages, setPages]       = useState(1);
  const [page, setPage]         = useState(1);
  const [loading, setLoading]   = useState(true);
  const [sectors, setSectors]   = useState<Sector[]>([]);

  const [sectorId, setSectorId] = useState("");
  const [minScore, setMinScore] = useState("");
  const [minYield, setMinYield] = useState("");
  const [maxPbv, setMaxPbv]     = useState("");
  const [sortBy, setSortBy]     = useState<SortKey>("fund_score");
  const [sortDir, setSortDir]   = useState<"asc" | "desc">("desc");

  const perPage = 50;

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [data, secs] = await Promise.all([
        api.getFundamentals({
          sector_id:  sectorId  ? Number(sectorId)  : undefined,
          min_score:  minScore  ? Number(minScore)  : undefined,
          min_yield:  minYield  ? Number(minYield)  : undefined,
          max_pbv:    maxPbv    ? Number(maxPbv)    : undefined,
          sort_by:    sortBy,
          sort_dir:   sortDir,
          page,
          per_page:   perPage,
        }),
        sectors.length ? Promise.resolve(sectors) : api.getSectors(),
      ]);
      setItems(data.items);
      setTotal(data.total);
      setPages(data.pages);
      if (!sectors.length) setSectors(secs);
    } finally {
      setLoading(false);
    }
  }, [sectorId, minScore, minYield, maxPbv, sortBy, sortDir, page, sectors.length]);

  useEffect(() => { load(); }, [load]);

  function toggleSort(col: SortKey) {
    if (sortBy === col) {
      setSortDir(d => d === "desc" ? "asc" : "desc");
    } else {
      setSortBy(col);
      setSortDir("desc");
    }
    setPage(1);
  }

  function SortTh({ col, children, cls }: { col: SortKey; children: React.ReactNode; cls?: string }) {
    const active = sortBy === col;
    return (
      <th
        onClick={() => toggleSort(col)}
        className={cn(
          "px-3 py-2.5 text-right text-xs font-medium uppercase tracking-wide cursor-pointer select-none whitespace-nowrap",
          active ? "text-[var(--accent-foreground)]" : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]",
          cls
        )}
      >
        {children}{active ? (sortDir === "desc" ? " ↓" : " ↑") : ""}
      </th>
    );
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-bold">Fundamental Screener</h1>
        <p className="text-sm text-[var(--muted-foreground)] mt-0.5">
          Scoring 0–100 berdasarkan valuasi, dividen, kualitas, dan pertumbuhan
        </p>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap gap-2 items-center">
        <select
          value={sectorId}
          onChange={e => { setSectorId(e.target.value); setPage(1); }}
          className="px-2 py-1.5 bg-[var(--card)] border border-[var(--border)] rounded text-sm"
        >
          <option value="">All Sectors</option>
          {sectors.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>

        <select
          value={minScore}
          onChange={e => { setMinScore(e.target.value); setPage(1); }}
          className="px-2 py-1.5 bg-[var(--card)] border border-[var(--border)] rounded text-sm"
        >
          <option value="">Any Score</option>
          <option value="80">80+ Excellent</option>
          <option value="60">60+ Good</option>
          <option value="40">40+ Fair</option>
        </select>

        <select
          value={minYield}
          onChange={e => { setMinYield(e.target.value); setPage(1); }}
          className="px-2 py-1.5 bg-[var(--card)] border border-[var(--border)] rounded text-sm"
        >
          <option value="">Any Yield</option>
          <option value="5">Yield ≥ 5%</option>
          <option value="3">Yield ≥ 3%</option>
          <option value="1">Yield ≥ 1%</option>
        </select>

        <select
          value={maxPbv}
          onChange={e => { setMaxPbv(e.target.value); setPage(1); }}
          className="px-2 py-1.5 bg-[var(--card)] border border-[var(--border)] rounded text-sm"
        >
          <option value="">Any PBV</option>
          <option value="1">PBV &lt; 1</option>
          <option value="2">PBV &lt; 2</option>
          <option value="3">PBV &lt; 3</option>
        </select>

        <span className="text-xs text-[var(--muted-foreground)] ml-auto">
          {total.toLocaleString()} saham
        </span>
      </div>

      {/* Table */}
      <div className="overflow-x-auto rounded-lg border border-[var(--border)]">
        <table className="w-full text-sm">
          <thead className="bg-[var(--muted)]/30 border-b border-[var(--border)]">
            <tr>
              <th className="px-3 py-2.5 text-left text-xs font-medium uppercase tracking-wide text-[var(--muted-foreground)] w-8">#</th>
              <th
                onClick={() => toggleSort("ticker")}
                className="px-3 py-2.5 text-left text-xs font-medium uppercase tracking-wide cursor-pointer text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
              >
                Ticker{sortBy === "ticker" ? (sortDir === "desc" ? " ↓" : " ↑") : ""}
              </th>
              <th className="px-3 py-2.5 text-left text-xs font-medium uppercase tracking-wide text-[var(--muted-foreground)] hidden md:table-cell">Sektor</th>
              <SortTh col="fund_score">Score</SortTh>
              {/* Valuation */}
              <SortTh col="per">PER</SortTh>
              <SortTh col="pbv">PBV</SortTh>
              {/* Dividend */}
              <SortTh col="dividend_yield">Yield</SortTh>
              {/* Quality */}
              <SortTh col="roe" cls="hidden lg:table-cell">ROE</SortTh>
              <th className="px-3 py-2.5 text-right text-xs font-medium uppercase tracking-wide text-[var(--muted-foreground)] hidden lg:table-cell">D/E</th>
              <SortTh col="piotroski_score" cls="hidden xl:table-cell">Piotroski</SortTh>
              {/* Growth */}
              <SortTh col="revenue_growth" cls="hidden xl:table-cell">Rev Gr.</SortTh>
              <SortTh col="earnings_growth" cls="hidden xl:table-cell">EPS Gr.</SortTh>
              {/* Meta */}
              <SortTh col="market_cap" cls="hidden xl:table-cell">M.Cap</SortTh>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={13} className="px-4 py-12 text-center text-[var(--muted-foreground)]">
                  Loading...
                </td>
              </tr>
            ) : items.length === 0 ? (
              <tr>
                <td colSpan={13} className="px-4 py-12 text-center text-[var(--muted-foreground)]">
                  Tidak ada data
                </td>
              </tr>
            ) : items.map((item, i) => (
              <tr key={item.ticker} className="border-b border-[var(--border)] hover:bg-[var(--muted)]/20 transition-colors">
                <td className="px-3 py-2 text-xs text-[var(--muted-foreground)]">
                  {(page - 1) * perPage + i + 1}
                </td>
                <td className="px-3 py-2">
                  <Link href={`/chart/${item.ticker}`} className="font-mono font-semibold text-[var(--accent-foreground)] hover:underline text-sm">
                    {item.ticker}
                  </Link>
                  <div className="text-xs text-[var(--muted-foreground)] truncate max-w-[120px]">{item.name}</div>
                </td>
                <td className="px-3 py-2 text-xs text-[var(--muted-foreground)] hidden md:table-cell max-w-[100px] truncate">
                  {item.sector ?? "–"}
                </td>
                <td className="px-3 py-2 text-right">
                  <div className="flex flex-col items-end gap-0.5">
                    <span className={cn("text-xs font-semibold px-2 py-0.5 rounded-full", GRADE_COLORS[item.grade] ?? "")}>
                      {item.fund_score}
                    </span>
                    <span className="text-[10px] text-[var(--muted-foreground)]">{item.grade}</span>
                  </div>
                </td>
                {/* Valuation */}
                <td className={cn("px-3 py-2 text-right font-mono text-xs", metricColor(item.per, 15, 30))}>
                  {item.per ? fmt(item.per) : "–"}
                </td>
                <td className={cn("px-3 py-2 text-right font-mono text-xs", metricColor(item.pbv, 1, 3))}>
                  {item.pbv ? fmt(item.pbv) : "–"}
                </td>
                {/* Dividend */}
                {/* Dividend — stored as decimal (0.0525 = 5.25%) */}
                <td className={cn("px-3 py-2 text-right font-mono text-xs", item.dividend_yield && item.dividend_yield * 100 >= 3 ? "text-emerald-400" : "")}>
                  {item.dividend_yield ? `${fmt(item.dividend_yield * 100)}%` : "–"}
                </td>
                {/* Quality */}
                {/* ROE — stored as decimal (0.082 = 8.2%) */}
                <td className={cn("px-3 py-2 text-right font-mono text-xs hidden lg:table-cell", item.roe && item.roe * 100 >= 15 ? "text-emerald-400" : item.roe && item.roe < 0 ? "text-red-400" : "")}>
                  {item.roe ? `${fmt(item.roe * 100)}%` : "–"}
                </td>
                <td className={cn("px-3 py-2 text-right font-mono text-xs hidden lg:table-cell", metricColor(item.debt_to_equity, 1, 3))}>
                  {item.debt_to_equity ? fmt(item.debt_to_equity) : "–"}
                </td>
                <td className="px-3 py-2 text-right text-xs hidden xl:table-cell">
                  {item.piotroski_score != null ? (
                    <span className={cn("font-mono", item.piotroski_score >= 7 ? "text-emerald-400" : item.piotroski_score <= 3 ? "text-red-400" : "")}>
                      {item.piotroski_score}/9
                    </span>
                  ) : "–"}
                </td>
                {/* Growth */}
                <td className={cn("px-3 py-2 text-right font-mono text-xs hidden xl:table-cell", pctColor(item.revenue_growth))}>
                  {item.revenue_growth != null ? `${item.revenue_growth > 0 ? "+" : ""}${fmt(item.revenue_growth)}%` : "–"}
                </td>
                <td className={cn("px-3 py-2 text-right font-mono text-xs hidden xl:table-cell", pctColor(item.earnings_growth))}>
                  {item.earnings_growth != null ? `${item.earnings_growth > 0 ? "+" : ""}${fmt(item.earnings_growth)}%` : "–"}
                </td>
                {/* Meta */}
                <td className="px-3 py-2 text-right text-xs text-[var(--muted-foreground)] hidden xl:table-cell">
                  {fmtCap(item.market_cap)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      {pages > 1 && (
        <div className="flex items-center justify-between text-sm">
          <span className="text-[var(--muted-foreground)] text-xs">
            Halaman {page} / {pages} · {total.toLocaleString()} saham
          </span>
          <div className="flex gap-2">
            <button
              onClick={() => setPage(p => Math.max(1, p - 1))}
              disabled={page === 1}
              className="px-3 py-1.5 rounded border border-[var(--border)] text-xs disabled:opacity-40 hover:bg-[var(--muted)]/30"
            >
              ← Prev
            </button>
            <button
              onClick={() => setPage(p => Math.min(pages, p + 1))}
              disabled={page === pages}
              className="px-3 py-1.5 rounded border border-[var(--border)] text-xs disabled:opacity-40 hover:bg-[var(--muted)]/30"
            >
              Next →
            </button>
          </div>
        </div>
      )}

      {/* Score legend */}
      <div className="text-xs text-[var(--muted-foreground)] flex flex-wrap gap-3 pt-1 border-t border-[var(--border)]">
        <span>Score = Valuasi (30) + Dividen (20) + Kualitas (30) + Pertumbuhan (20)</span>
        <span className="text-emerald-400">■ Excellent 80+</span>
        <span className="text-blue-400">■ Good 60-79</span>
        <span className="text-yellow-400">■ Fair 40-59</span>
        <span className="text-red-400">■ Poor &lt;40</span>
      </div>
    </div>
  );
}
