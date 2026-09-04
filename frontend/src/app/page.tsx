"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api, DashboardSummary, Signal, Mover, SectorHeatmap } from "@/lib/api";
import { formatNumber, formatPercent, getChangeColor, getScoreBg, cn } from "@/lib/utils";
import { TrendingUp, TrendingDown, BarChart3, Activity, ArrowRight } from "lucide-react";

export default function DashboardPage() {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [signals, setSignals] = useState<Signal[]>([]);
  const [gainers, setGainers] = useState<Mover[]>([]);
  const [losers, setLosers] = useState<Mover[]>([]);
  const [heatmap, setHeatmap] = useState<SectorHeatmap[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      try {
        const [sum, sig, gain, lose, heat] = await Promise.all([
          api.getDashboardSummary(),
          api.getSignals({ per_page: 5, sort_by: "total_score", sort_dir: "desc" }),
          api.getMovers({ mover_type: "gainer", limit: 5 }),
          api.getMovers({ mover_type: "loser", limit: 5 }),
          api.getHeatmap({ period: "daily" }),
        ]);
        setSummary(sum);
        setSignals(sig.items);
        setGainers(gain);
        setLosers(lose);
        setHeatmap(heat);
      } catch (e) {
        console.error("Failed to load dashboard:", e);
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  if (loading) {
    return <div className="flex items-center justify-center h-64 text-[var(--muted-foreground)]">Loading dashboard...</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Dashboard</h1>
        {summary && <span className="text-[var(--muted-foreground)]">{summary.date}</span>}
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <SummaryCard
          title="Total Signals"
          value={summary?.total_signals ?? 0}
          icon={<Activity size={20} />}
          color="text-blue-400"
        />
        <SummaryCard
          title="Strong (>=75)"
          value={summary?.strong_signals ?? 0}
          icon={<TrendingUp size={20} />}
          color="text-green-400"
        />
        <SummaryCard
          title="Moderate (55-74)"
          value={summary?.moderate_signals ?? 0}
          icon={<BarChart3 size={20} />}
          color="text-yellow-400"
        />
        <SummaryCard
          title="Stocks with Data"
          value={`${summary?.stocks_with_data ?? 0} / ${summary?.total_stocks ?? 0}`}
          icon={<Activity size={20} />}
          color="text-purple-400"
        />
      </div>

      {/* Top Signals + Sector Heatmap */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Top 5 Signals */}
        <div className="lg:col-span-2 bg-[var(--card)] rounded-xl border border-[var(--border)] p-4">
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-semibold">Top Buy Signals</h2>
            <Link href="/signals" className="text-sm text-[var(--accent-foreground)] hover:underline flex items-center gap-1">
              View All <ArrowRight size={14} />
            </Link>
          </div>
          {signals.length === 0 ? (
            <p className="text-[var(--muted-foreground)] text-sm py-8 text-center">No signals available. Run data fetch first.</p>
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--border)] text-[var(--muted-foreground)]">
                  <th className="pb-2 pr-2">#</th>
                  <th className="pb-2 pr-2">Ticker</th>
                  <th className="pb-2 pr-2">Score</th>
                  <th className="pb-2 pr-2">Confidence</th>
                  <th className="pb-2 pr-2">Risk</th>
                  <th className="pb-2 pr-2">Market Cap</th>
                  <th className="pb-2">Entry</th>
                </tr>
              </thead>
              <tbody>
                {signals.map((s, i) => (
                  <tr key={s.id} className="border-b border-[var(--border)] hover:bg-[var(--muted)]">
                    <td className="py-2 pr-2">{i + 1}</td>
                    <td className="py-2 pr-2">
                      <Link href={`/chart/${s.ticker}`} className="text-[var(--accent-foreground)] hover:underline font-medium">
                        {s.ticker}
                      </Link>
                    </td>
                    <td className="py-2 pr-2">
                      <span className={cn("px-2 py-0.5 rounded text-xs font-medium", getScoreBg(s.total_score))}>
                        {s.total_score.toFixed(0)}
                      </span>
                    </td>
                    <td className="py-2 pr-2 capitalize">{s.confidence}</td>
                    <td className="py-2 pr-2 capitalize">{s.risk_level.replace("_", " ")}</td>
                    <td className="py-2 pr-2">{s.market_cap_display ?? (s.market_cap_category ? s.market_cap_category.charAt(0).toUpperCase() + s.market_cap_category.slice(1) : "N/A")}</td>
                    <td className="py-2">{formatNumber(s.entry_price)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        {/* Sector Heatmap Mini */}
        <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-4">
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-semibold">Sector Heatmap</h2>
            <Link href="/heatmap" className="text-sm text-[var(--accent-foreground)] hover:underline flex items-center gap-1">
              Full View <ArrowRight size={14} />
            </Link>
          </div>
          {heatmap.length === 0 ? (
            <p className="text-[var(--muted-foreground)] text-sm py-8 text-center">No data available</p>
          ) : (
            <div className="space-y-2">
              {heatmap.map((h) => (
                <div key={h.sector_slug} className="flex items-center justify-between py-1.5 px-2 rounded hover:bg-[var(--muted)]">
                  <span className="text-sm truncate flex-1">{h.sector_name}</span>
                  <span className={cn("text-sm font-medium ml-2", getChangeColor(h.avg_change_pct))}>
                    {formatPercent(h.avg_change_pct)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Gainers + Losers */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <MoverTable title="Top Gainers" icon={<TrendingUp size={18} className="text-green-400" />} movers={gainers} href="/movers?type=gainer" />
        <MoverTable title="Top Losers" icon={<TrendingDown size={18} className="text-red-400" />} movers={losers} href="/movers?type=loser" />
      </div>
    </div>
  );
}

function SummaryCard({ title, value, icon, color }: { title: string; value: string | number; icon: React.ReactNode; color: string }) {
  return (
    <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-4">
      <div className="flex items-center justify-between mb-2">
        <span className="text-xs text-[var(--muted-foreground)]">{title}</span>
        <span className={color}>{icon}</span>
      </div>
      <p className="text-2xl font-bold">{value}</p>
    </div>
  );
}

function MoverTable({ title, icon, movers, href }: { title: string; icon: React.ReactNode; movers: Mover[]; href: string }) {
  return (
    <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-4">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          {icon}
          <h2 className="font-semibold">{title}</h2>
        </div>
        <Link href={href} className="text-sm text-[var(--accent-foreground)] hover:underline flex items-center gap-1">
          More <ArrowRight size={14} />
        </Link>
      </div>
      {movers.length === 0 ? (
        <p className="text-[var(--muted-foreground)] text-sm py-4 text-center">No data</p>
      ) : (
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-[var(--border)] text-[var(--muted-foreground)]">
              <th className="pb-2 pr-2 text-left">Ticker</th>
              <th className="pb-2 pr-2 text-right">Open</th>
              <th className="pb-2 pr-2 text-right">Close</th>
              <th className="pb-2 pr-2 text-right text-xs">Vol (lot)</th>
              <th className="pb-2 text-right">Change</th>
            </tr>
          </thead>
          <tbody>
            {movers.map((m) => (
              <tr key={m.ticker} className="border-b border-[var(--border)] hover:bg-[var(--muted)]">
                <td className="py-2 pr-2">
                  <Link href={`/chart/${m.ticker}`} className="text-[var(--accent-foreground)] hover:underline font-medium">
                    {m.ticker}
                  </Link>
                </td>
                <td className="py-2 pr-2 text-right">{formatNumber(m.open)}</td>
                <td className="py-2 pr-2 text-right">{formatNumber(m.close)}</td>
                <td className="py-2 pr-2 text-right text-[var(--muted-foreground)] text-xs">
                  {m.volume ? (m.volume / 100).toLocaleString("id-ID", { maximumFractionDigits: 0 }) : "-"}
                </td>
                <td className={cn("py-2 text-right font-medium", getChangeColor(m.change_pct))}>
                  {formatPercent(m.change_pct)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
