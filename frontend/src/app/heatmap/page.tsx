"use client";

import { useEffect, useState } from "react";
import { api, SectorHeatmap } from "@/lib/api";
import { formatPercent, getChangeColor, cn } from "@/lib/utils";
import { DateNavigator } from "@/components/ui/date-navigator";

const PERIODS = [
  { key: "daily", label: "Daily" },
  { key: "weekly", label: "Weekly" },
  { key: "monthly", label: "Monthly" },
];

export default function HeatmapPage() {
  const [heatmap, setHeatmap] = useState<SectorHeatmap[]>([]);
  const [tradingDates, setTradingDates] = useState<string[]>([]);
  const [period, setPeriod] = useState("daily");
  const [endDate, setEndDate] = useState("");
  const [startDate, setStartDate] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.getTradingDates().then((dates) => {
      setTradingDates(dates);
      if (dates.length && !endDate) setEndDate(dates[0]);
    }).catch(console.error);
  }, []);

  useEffect(() => {
    if (!endDate) return;
    async function load() {
      setLoading(true);
      try {
        const data = await api.getHeatmap({
          period,
          start_date: startDate || undefined,
          end_date: endDate || undefined,
        });
        setHeatmap(data);
      } catch (e) {
        console.error(e);
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [period, startDate, endDate]);

  const maxAbs = Math.max(...heatmap.map((h) => Math.abs(h.avg_change_pct)), 1);

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Sector Heatmap</h1>

      {/* Date Navigation */}
      {tradingDates.length > 0 && (
        <DateNavigator
          currentDate={endDate}
          dates={tradingDates}
          onDateChange={(d) => { setEndDate(d); setStartDate(""); }}
        />
      )}

      {/* Period + Custom Range */}
      <div className="flex items-center gap-3 flex-wrap">
        {PERIODS.map((p) => (
          <button
            key={p.key}
            onClick={() => { setPeriod(p.key); setStartDate(""); }}
            className={cn(
              "px-4 py-2 rounded-lg text-sm",
              period === p.key
                ? "bg-[var(--accent)] text-[var(--accent-foreground)] font-medium"
                : "bg-[var(--card)] border border-[var(--border)] text-[var(--muted-foreground)] hover:bg-[var(--muted)]"
            )}
          >
            {p.label}
          </button>
        ))}
        <div className="flex items-center gap-2 ml-4">
          <span className="text-xs text-[var(--muted-foreground)]">Custom range:</span>
          <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="px-2 py-1.5 bg-[var(--card)] border border-[var(--border)] rounded text-sm" />
          <span className="text-[var(--muted-foreground)]">to</span>
          <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className="px-2 py-1.5 bg-[var(--card)] border border-[var(--border)] rounded text-sm" />
        </div>
      </div>

      {loading ? (
        <div className="text-center py-12 text-[var(--muted-foreground)]">Loading...</div>
      ) : !heatmap.length ? (
        <div className="text-center py-12 text-[var(--muted-foreground)]">No data available</div>
      ) : (
        <>
          {/* Treemap-style grid */}
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3">
            {heatmap.map((h) => {
              const intensity = Math.min(Math.abs(h.avg_change_pct) / maxAbs, 1);
              const bg = h.avg_change_pct >= 0
                ? `rgba(34, 197, 94, ${0.1 + intensity * 0.4})`
                : `rgba(239, 68, 68, ${0.1 + intensity * 0.4})`;

              return (
                <div
                  key={h.sector_slug}
                  className="rounded-xl border border-[var(--border)] p-4 transition-all hover:scale-[1.02]"
                  style={{ backgroundColor: bg }}
                >
                  <h3 className="font-semibold text-sm mb-1">{h.sector_name}</h3>
                  <p className={cn("text-2xl font-bold", getChangeColor(h.avg_change_pct))}>
                    {formatPercent(h.avg_change_pct)}
                  </p>
                  <div className="mt-2 text-xs text-[var(--muted-foreground)] space-y-0.5">
                    <p>{h.stock_count} stocks | {h.advancers} up, {h.decliners} down</p>
                    {h.top_gainer && (
                      <p className="text-green-400">Top: {h.top_gainer} ({formatPercent(h.top_gainer_pct ?? 0)})</p>
                    )}
                    {h.top_loser && (
                      <p className="text-red-400">Bot: {h.top_loser} ({formatPercent(h.top_loser_pct ?? 0)})</p>
                    )}
                  </div>
                </div>
              );
            })}
          </div>

          {/* Detail Table */}
          <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--border)] text-[var(--muted-foreground)]">
                  <th className="p-3 text-left">Sector</th>
                  <th className="p-3 text-right">Avg Change</th>
                  <th className="p-3 text-right">Stocks</th>
                  <th className="p-3 text-right">Advancers</th>
                  <th className="p-3 text-right">Decliners</th>
                  <th className="p-3 text-left">Top Gainer</th>
                  <th className="p-3 text-left">Top Loser</th>
                </tr>
              </thead>
              <tbody>
                {heatmap.map((h) => (
                  <tr key={h.sector_slug} className="border-b border-[var(--border)] hover:bg-[var(--muted)]">
                    <td className="p-3 font-medium">{h.sector_name}</td>
                    <td className={cn("p-3 text-right font-medium", getChangeColor(h.avg_change_pct))}>
                      {formatPercent(h.avg_change_pct)}
                    </td>
                    <td className="p-3 text-right">{h.stock_count}</td>
                    <td className="p-3 text-right text-green-400">{h.advancers}</td>
                    <td className="p-3 text-right text-red-400">{h.decliners}</td>
                    <td className="p-3 text-green-400">{h.top_gainer ?? "-"} {h.top_gainer_pct != null ? `(${formatPercent(h.top_gainer_pct)})` : ""}</td>
                    <td className="p-3 text-red-400">{h.top_loser ?? "-"} {h.top_loser_pct != null ? `(${formatPercent(h.top_loser_pct)})` : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
