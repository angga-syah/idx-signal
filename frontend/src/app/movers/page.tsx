"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api, Mover, Sector } from "@/lib/api";
import { formatNumber, formatPercent, formatValue, formatTradingValue, getChangeColor, cn, exportToCSV } from "@/lib/utils";
import { Download, TrendingUp, TrendingDown, Activity } from "lucide-react";
import { DateNavigator } from "@/components/ui/date-navigator";

const TABS = [
  { key: "gainer", label: "Top Gainers", icon: TrendingUp, color: "text-green-400" },
  { key: "loser", label: "Top Losers", icon: TrendingDown, color: "text-red-400" },
  { key: "active", label: "Most Active", icon: Activity, color: "text-blue-400" },
];

export default function MoversPage() {
  const [tab, setTab] = useState("gainer");
  const [movers, setMovers] = useState<Mover[]>([]);
  const [sectors, setSectors] = useState<Sector[]>([]);
  const [tradingDates, setTradingDates] = useState<string[]>([]);
  const [targetDate, setTargetDate] = useState("");
  const [sectorId, setSectorId] = useState("");
  const [loading, setLoading] = useState(true);

  // Load trading dates on mount; auto-select most recent date
  useEffect(() => {
    api.getTradingDates().then((dates) => {
      setTradingDates(dates);
      if (dates.length && !targetDate) setTargetDate(dates[0]);
    }).catch(console.error);
  }, []);

  useEffect(() => {
    async function load() {
      setLoading(true);
      try {
        const [data, secs] = await Promise.all([
          api.getMovers({
            mover_type: tab,
            target_date: targetDate || undefined,
            sector_id: sectorId ? Number(sectorId) : undefined,
            limit: 50,
          }),
          sectors.length ? Promise.resolve(sectors) : api.getSectors(),
        ]);
        setMovers(data);
        if (!sectors.length) setSectors(secs as Sector[]);
      } catch (e) {
        console.error(e);
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [tab, targetDate, sectorId]);

  const exportToExcel = () => {
    if (!movers.length) return;
    const data = movers.map((m) => ({
      Rank: m.rank,
      Ticker: m.ticker,
      Name: m.name,
      Sector: m.sector_name,
      Open: m.open,
      High: m.high,
      Low: m.low,
      Close: m.close,
      "Change %": m.change_pct,
      "Volume (lot)": Math.round(m.volume / 100),
      "Nilai (IDR)": m.nilai ?? Math.round(m.close * m.volume),
      Frekuensi: m.frequency ?? "",
      Source: m.source ?? "db",
    }));
    exportToCSV(data, `${tab}_${targetDate || "latest"}.csv`);
  };

  const isIdxSource = movers.length > 0 && movers[0].source === "idx";

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-3">
          <h1 className="text-2xl font-bold">Market Movers</h1>
          {isIdxSource && (
            <span className="text-xs px-2 py-0.5 rounded-full bg-blue-500/15 text-blue-400 border border-blue-500/30">
              IDX Data
            </span>
          )}
        </div>
        <button onClick={exportToExcel} className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-green-600/20 text-green-400 border border-green-600/30 text-sm hover:bg-green-600/30">
          <Download size={14} /> Export Excel
        </button>
      </div>

      {/* Tabs */}
      <div className="flex items-center gap-1.5 md:gap-2">
        {TABS.map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.key}
              onClick={() => setTab(t.key)}
              className={cn(
                "flex items-center gap-1 md:gap-1.5 px-2.5 md:px-4 py-1.5 md:py-2 rounded-lg text-xs md:text-sm transition-colors",
                tab === t.key
                  ? "bg-[var(--accent)] text-[var(--accent-foreground)] font-medium"
                  : "bg-[var(--card)] border border-[var(--border)] text-[var(--muted-foreground)] hover:bg-[var(--muted)]"
              )}
            >
              <Icon size={14} className={tab === t.key ? t.color : ""} />
              <span className="hidden sm:inline">{t.label}</span>
              <span className="sm:hidden">{t.key === "gainer" ? "Gain" : t.key === "loser" ? "Loss" : "Active"}</span>
            </button>
          );
        })}
      </div>

      {/* Date Navigation + Sector Filter */}
      <div className="flex items-center gap-4 flex-wrap">
        {tradingDates.length > 0 && targetDate && (
          <DateNavigator
            currentDate={targetDate}
            dates={tradingDates}
            onDateChange={setTargetDate}
          />
        )}
        <select value={sectorId} onChange={(e) => setSectorId(e.target.value)} className="px-2 py-1.5 bg-[var(--card)] border border-[var(--border)] rounded-lg text-sm">
          <option value="">All Sectors</option>
          {sectors.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
      </div>

      {/* Table */}
      {loading ? (
        <div className="text-center py-12 text-[var(--muted-foreground)]">Loading...</div>
      ) : !movers.length ? (
        <div className="text-center py-12 text-[var(--muted-foreground)]">No data available</div>
      ) : (
        <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-[var(--border)] text-[var(--muted-foreground)]">
                <th className="p-2 md:p-3 text-left">#</th>
                <th className="p-2 md:p-3 text-left">Ticker</th>
                <th className="p-2 md:p-3 text-left hidden sm:table-cell">Name</th>
                <th className="p-2 md:p-3 text-left hidden lg:table-cell">Sector</th>
                <th className="p-2 md:p-3 text-right hidden md:table-cell">Open</th>
                <th className="p-2 md:p-3 text-right hidden lg:table-cell">High</th>
                <th className="p-2 md:p-3 text-right hidden lg:table-cell">Low</th>
                <th className="p-2 md:p-3 text-right">Close</th>
                <th className="p-2 md:p-3 text-right">Change</th>
                <th className="p-2 md:p-3 text-right hidden sm:table-cell">Volume (lot)</th>
                <th className="p-2 md:p-3 text-right hidden md:table-cell">Nilai</th>
                {tab === "active" && <th className="p-2 md:p-3 text-right hidden lg:table-cell">Frekuensi</th>}
              </tr>
            </thead>
            <tbody>
              {movers.map((m) => (
                <tr key={m.ticker} className="border-b border-[var(--border)] hover:bg-[var(--muted)]">
                  <td className="p-2 md:p-3">{m.rank}</td>
                  <td className="p-2 md:p-3">
                    <Link href={`/chart/${m.ticker}`} className="text-[var(--accent-foreground)] hover:underline font-medium text-xs md:text-sm">
                      {m.ticker}
                    </Link>
                  </td>
                  <td className="p-2 md:p-3 max-w-[200px] truncate hidden sm:table-cell">{m.name}</td>
                  <td className="p-2 md:p-3 text-xs hidden lg:table-cell">{m.sector_name}</td>
                  <td className="p-2 md:p-3 text-right hidden md:table-cell">{formatNumber(m.open)}</td>
                  <td className="p-2 md:p-3 text-right hidden lg:table-cell">{formatNumber(m.high)}</td>
                  <td className="p-2 md:p-3 text-right hidden lg:table-cell">{formatNumber(m.low)}</td>
                  <td className="p-2 md:p-3 text-right text-xs md:text-sm">{formatNumber(m.close)}</td>
                  <td className={cn("p-2 md:p-3 text-right font-medium text-xs md:text-sm", getChangeColor(m.change_pct))}>
                    {formatPercent(m.change_pct)}
                  </td>
                  <td className="p-2 md:p-3 text-right hidden sm:table-cell">
                    {m.volume ? Math.round(m.volume / 100).toLocaleString("id-ID") : "-"}
                  </td>
                  <td className="p-2 md:p-3 text-right text-[var(--muted-foreground)] hidden md:table-cell">
                    {m.nilai ? formatValue(m.nilai) : (m.volume && m.close ? formatTradingValue(m.close, m.volume) : "-")}
                  </td>
                  {tab === "active" && (
                    <td className="p-2 md:p-3 text-right text-[var(--muted-foreground)] hidden lg:table-cell">
                      {m.frequency ? m.frequency.toLocaleString("id-ID") : "-"}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
