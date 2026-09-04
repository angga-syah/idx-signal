"use client";

import { useEffect, useState, useMemo } from "react";
import Link from "next/link";
import { api, CaCalendar, CaCalendarDate, CaCalendarEvent, DividendPrediction, DividendPredictionsResponse } from "@/lib/api";
import { cn } from "@/lib/utils";
import { CalendarDays, ChevronRight, Info, TrendingUp, Star, ChevronUp, ChevronDown, ChevronsUpDown } from "lucide-react";

type SortKey = "days_until" | "div_yield" | "estimated_amount" | "confidence" | "frequency_per_year";
type SortDir = "asc" | "desc";

// Color map from backend
const COLOR_CLASS: Record<string, string> = {
  teal:   "bg-teal-500/20 text-teal-400 border-teal-500/30",
  orange: "bg-orange-500/20 text-orange-400 border-orange-500/30",
  blue:   "bg-blue-500/20 text-blue-400 border-blue-500/30",
  cyan:   "bg-cyan-500/20 text-cyan-400 border-cyan-500/30",
  purple: "bg-purple-500/20 text-purple-400 border-purple-500/30",
  green:  "bg-green-500/20 text-green-400 border-green-500/30",
  yellow: "bg-yellow-500/20 text-yellow-400 border-yellow-500/30",
  pink:   "bg-pink-500/20 text-pink-400 border-pink-500/30",
  red:    "bg-red-500/20 text-red-400 border-red-500/30",
  indigo: "bg-indigo-500/20 text-indigo-400 border-indigo-500/30",
  violet: "bg-violet-500/20 text-violet-400 border-violet-500/30",
  gray:   "bg-gray-500/20 text-gray-400 border-gray-500/30",
  emerald:"bg-emerald-500/20 text-emerald-400 border-emerald-500/30",
};

const DOT_CLASS: Record<string, string> = {
  teal:   "bg-teal-400",
  orange: "bg-orange-400",
  blue:   "bg-blue-400",
  cyan:   "bg-cyan-400",
  purple: "bg-purple-400",
  green:  "bg-green-400",
  yellow: "bg-yellow-400",
  pink:   "bg-pink-400",
  red:    "bg-red-400",
  indigo: "bg-indigo-400",
  violet: "bg-violet-400",
  gray:   "bg-gray-400",
  emerald:"bg-emerald-400",
};

const CA_TYPE_OPTIONS = [
  { value: "", label: "Semua Tipe" },
  { value: "dividenSaham", label: "Dividen" },
  { value: "stockSplit", label: "Stock Split" },
  { value: "hmetd", label: "Rights Issue" },
  { value: "sahamBonus", label: "Saham Bonus" },
  { value: "BuybackSaham", label: "Buyback" },
  { value: "reverseStock", label: "Reverse Stock" },
  { value: "waran", label: "Waran" },
  { value: "PrivatePlacement", label: "Private Placement" },
];

const AHEAD_OPTIONS = [
  { value: 30, label: "30 Hari" },
  { value: 60, label: "60 Hari" },
  { value: 90, label: "90 Hari" },
];

const PRED_AHEAD_OPTIONS = [
  { value: 60, label: "60 Hari" },
  { value: 90, label: "90 Hari" },
  { value: 180, label: "180 Hari" },
];

const CONF_OPTIONS = [
  { value: "", label: "Semua" },
  { value: "high", label: "High" },
  { value: "medium", label: "Medium" },
];

function formatDate(dateStr: string) {
  const d = new Date(dateStr + "T00:00:00");
  return d.toLocaleDateString("id-ID", { weekday: "short", day: "numeric", month: "short", year: "numeric" });
}

function formatDateShort(dateStr: string) {
  const d = new Date(dateStr + "T00:00:00");
  return d.toLocaleDateString("id-ID", { day: "numeric", month: "short", year: "numeric" });
}

function EventBadge({ event }: { event: CaCalendarEvent }) {
  const colorCls = COLOR_CLASS[event.color] ?? COLOR_CLASS.gray;
  return (
    <span className={cn("inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded border font-medium", colorCls)}>
      {event.ca_type}
      {event.ratio && <span className="opacity-70">({event.ratio})</span>}
      {event.amount && <span className="opacity-70">Rp {event.amount.toFixed(0)}</span>}
    </span>
  );
}

function ConfBadge({ confidence }: { confidence: string }) {
  const cls = confidence === "high"
    ? "bg-green-500/20 text-green-400 border-green-500/30"
    : confidence === "medium"
    ? "bg-yellow-500/20 text-yellow-400 border-yellow-500/30"
    : "bg-gray-500/20 text-gray-400 border-gray-500/30";
  const label = confidence === "high" ? "Tinggi" : confidence === "medium" ? "Sedang" : "Rendah";
  return (
    <span className={cn("inline-flex items-center text-xs px-2 py-0.5 rounded border font-medium", cls)}>
      {label}
    </span>
  );
}

function DateGroup({ group }: { group: CaCalendarDate }) {
  const isToday = group.is_today;
  const isPast = group.is_past;
  return (
    <div className={cn(
      "bg-[var(--card)] rounded-xl border p-4",
      isToday ? "border-[var(--accent)] ring-1 ring-[var(--accent)]" : "border-[var(--border)]",
      isPast ? "opacity-60" : ""
    )}>
      <div className="flex items-center gap-2 mb-3">
        <div className={cn("text-sm font-semibold", isToday ? "text-[var(--accent-foreground)]" : isPast ? "text-[var(--muted-foreground)]" : "text-[var(--foreground)]")}>
          {formatDate(group.date)}
        </div>
        {isToday && <span className="text-xs bg-[var(--accent)] text-[var(--accent-foreground)] px-2 py-0.5 rounded-full font-medium">Hari Ini</span>}
        {isPast && !isToday && <span className="text-xs text-[var(--muted-foreground)]">Sudah Lewat</span>}
        <span className="ml-auto text-xs text-[var(--muted-foreground)]">{group.events.length} event</span>
      </div>
      <div className="space-y-2">
        {group.events.map((ev) => {
          const dot = DOT_CLASS[ev.color] ?? DOT_CLASS.gray;
          return (
            <div key={ev.id} className="flex items-start gap-3">
              <div className={cn("w-2 h-2 rounded-full mt-1.5 shrink-0", dot)} />
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <Link href={`/chart/${ev.ticker}`} className="font-mono font-bold text-sm text-[var(--accent-foreground)] hover:underline">
                    {ev.ticker}
                  </Link>
                  <EventBadge event={ev} />
                  {ev.source === "yfinance" && <span className="text-xs text-[var(--muted-foreground)]">(yfinance)</span>}
                </div>
                {ev.detail && <p className="text-xs text-[var(--muted-foreground)] mt-0.5 truncate">{ev.detail}</p>}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function SummaryCard({ label, value, color }: { label: string; value: string | number; color?: string }) {
  return (
    <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-4">
      <p className="text-xs text-[var(--muted-foreground)] mb-1">{label}</p>
      <p className={cn("text-xl font-bold", color ?? "text-[var(--foreground)]")}>{value}</p>
    </div>
  );
}

function SortIcon({ col, sortKey, sortDir }: { col: SortKey; sortKey: SortKey; sortDir: SortDir }) {
  if (col !== sortKey) return <ChevronsUpDown size={11} className="opacity-30" />;
  return sortDir === "asc" ? <ChevronUp size={11} /> : <ChevronDown size={11} />;
}

function ThBtn({ label, col, sortKey, sortDir, onSort }: {
  label: string; col: SortKey; sortKey: SortKey; sortDir: SortDir;
  onSort: (c: SortKey) => void;
}) {
  return (
    <button onClick={() => onSort(col)}
      className="flex items-center gap-0.5 hover:text-[var(--foreground)] transition-colors">
      {label}<SortIcon col={col} sortKey={sortKey} sortDir={sortDir} />
    </button>
  );
}

// ─── Tab: Kalender CA ────────────────────────────────────────────────────────

function CalendarTab() {
  const [caType, setCaType] = useState("");
  const [daysAhead, setDaysAhead] = useState(60);
  const [data, setData] = useState<CaCalendar | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    api.getCaCalendar({ days_back: 7, days_ahead: daysAhead, ca_type: caType || undefined })
      .then(setData).catch(console.error).finally(() => setLoading(false));
  }, [daysAhead, caType]);

  const upcomingDates = data?.dates.filter((d) => !d.is_past) ?? [];
  const pastDates = data?.dates.filter((d) => d.is_past) ?? [];
  const typeEntries = data ? Object.entries(data.type_counts).sort((a, b) => b[1] - a[1]) : [];

  return (
    <div className="space-y-4">
      {/* Filters */}
      <div className="flex flex-wrap gap-2 items-center">
        <select value={caType} onChange={(e) => setCaType(e.target.value)}
          className="bg-[var(--card)] border border-[var(--border)] rounded-lg px-3 py-1.5 text-sm text-[var(--foreground)] focus:outline-none">
          {CA_TYPE_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
        <div className="flex gap-1">
          {AHEAD_OPTIONS.map((o) => (
            <button key={o.value} onClick={() => setDaysAhead(o.value)}
              className={cn("px-3 py-1.5 rounded-lg text-sm border transition-colors",
                daysAhead === o.value
                  ? "bg-[var(--accent)] text-[var(--accent-foreground)] border-[var(--accent)]"
                  : "border-[var(--border)] text-[var(--muted-foreground)] hover:text-[var(--foreground)]")}>
              {o.label}
            </button>
          ))}
        </div>
      </div>

      {/* Summary */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <SummaryCard label="Total Upcoming" value={data?.upcoming_count ?? "—"} color="text-[var(--accent-foreground)]" />
        <SummaryCard label="Dividen" value={data?.type_counts["Dividen Saham"] ?? 0} color="text-teal-400" />
        <SummaryCard label="Rights Issue" value={(data?.type_counts["Rights Issue"] ?? 0) + (data?.type_counts["Rights Issue (Tanpa HMETD)"] ?? 0)} color="text-blue-400" />
        <SummaryCard label="Stock Split" value={data?.type_counts["Stock Split"] ?? 0} color="text-orange-400" />
      </div>

      <div className="flex items-start gap-2.5 bg-blue-500/10 border border-blue-500/20 rounded-lg p-3 text-xs text-blue-300">
        <Info size={14} className="shrink-0 mt-0.5" />
        <span>
          <strong>Next Earnings</strong> tidak tersedia di kalender ini.
          Untuk melihatnya, buka halaman chart saham → bagian Corporate Actions → kartu biru "Next Earnings".
        </span>
      </div>

      {typeEntries.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {typeEntries.map(([type, count]) => (
            <span key={type} className="text-xs bg-[var(--muted)] px-2 py-1 rounded-full text-[var(--muted-foreground)]">
              {type}: <strong className="text-[var(--foreground)]">{count}</strong>
            </span>
          ))}
        </div>
      )}

      {loading ? (
        <div className="space-y-3">
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="h-24 bg-[var(--card)] rounded-xl border border-[var(--border)] animate-pulse" />
          ))}
        </div>
      ) : (
        <>
          <div>
            <h2 className="text-sm font-semibold text-[var(--muted-foreground)] uppercase tracking-wide mb-3 flex items-center gap-1">
              <ChevronRight size={14} /> Mendatang ({upcomingDates.length} tanggal)
            </h2>
            {upcomingDates.length === 0
              ? <div className="text-center py-10 text-[var(--muted-foreground)]">Tidak ada event aksi korporasi mendatang</div>
              : <div className="space-y-3">{upcomingDates.map((g) => <DateGroup key={g.date} group={g} />)}</div>}
          </div>
          {pastDates.length > 0 && (
            <div>
              <h2 className="text-sm font-semibold text-[var(--muted-foreground)] uppercase tracking-wide mb-3">
                7 Hari Lalu ({pastDates.length} tanggal)
              </h2>
              <div className="space-y-3">{pastDates.slice().reverse().map((g) => <DateGroup key={g.date} group={g} />)}</div>
            </div>
          )}
        </>
      )}
    </div>
  );
}

// ─── Tab: Prediksi Dividen ───────────────────────────────────────────────────

const CONF_ORDER: Record<string, number> = { high: 3, medium: 2, low: 1 };

function PredictionTab() {
  const [daysAhead, setDaysAhead] = useState(180);
  const [confFilter, setConfFilter] = useState("medium");
  const [windowOnly, setWindowOnly] = useState(false);
  const [freqFilter, setFreqFilter] = useState(0); // 0=all
  const [sortKey, setSortKey] = useState<SortKey>("days_until");
  const [sortDir, setSortDir] = useState<SortDir>("asc");
  const [data, setData] = useState<DividendPredictionsResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    api.getDividendPredictions({ days_ahead: daysAhead })
      .then(setData).catch(console.error).finally(() => setLoading(false));
  }, [daysAhead]);

  const handleSort = (col: SortKey) => {
    if (col === sortKey) setSortDir(d => d === "asc" ? "desc" : "asc");
    else { setSortKey(col); setSortDir(col === "div_yield" || col === "estimated_amount" ? "desc" : "asc"); }
  };

  const displayed = useMemo(() => {
    let list = data?.predictions ?? [];
    if (windowOnly) list = list.filter(p => p.in_buy_window);
    if (confFilter) list = list.filter(p => CONF_ORDER[p.confidence] >= CONF_ORDER[confFilter]);
    if (freqFilter) list = list.filter(p => p.frequency_per_year === freqFilter);
    return [...list].sort((a, b) => {
      let av: number, bv: number;
      if (sortKey === "confidence") { av = CONF_ORDER[a.confidence]; bv = CONF_ORDER[b.confidence]; }
      else if (sortKey === "div_yield") { av = a.div_yield ?? -1; bv = b.div_yield ?? -1; }
      else { av = (a as any)[sortKey] ?? 0; bv = (b as any)[sortKey] ?? 0; }
      return sortDir === "asc" ? av - bv : bv - av;
    });
  }, [data, windowOnly, confFilter, freqFilter, sortKey, sortDir]);

  const inWindow = displayed.filter(p => p.in_buy_window).length;

  return (
    <div className="space-y-3">
      {/* Compact filters row */}
      <div className="flex flex-wrap gap-2 items-center">
        <div className="flex gap-1">
          {PRED_AHEAD_OPTIONS.map((o) => (
            <button key={o.value} onClick={() => setDaysAhead(o.value)}
              className={cn("px-3 py-1.5 rounded-lg text-sm border transition-colors",
                daysAhead === o.value
                  ? "bg-[var(--accent)] text-[var(--accent-foreground)] border-[var(--accent)]"
                  : "border-[var(--border)] text-[var(--muted-foreground)] hover:text-[var(--foreground)]")}>
              {o.label}
            </button>
          ))}
        </div>
        <select value={confFilter} onChange={(e) => setConfFilter(e.target.value)}
          className="bg-[var(--card)] border border-[var(--border)] rounded-lg px-3 py-1.5 text-sm text-[var(--foreground)] focus:outline-none">
          {CONF_OPTIONS.map((o) => <option key={o.value} value={o.value}>Min: {o.label || "Semua"}</option>)}
        </select>
        <select value={freqFilter} onChange={(e) => setFreqFilter(Number(e.target.value))}
          className="bg-[var(--card)] border border-[var(--border)] rounded-lg px-3 py-1.5 text-sm text-[var(--foreground)] focus:outline-none">
          <option value={0}>Semua Frekuensi</option>
          <option value={1}>1x / tahun</option>
          <option value={2}>2x / tahun</option>
          <option value={4}>4x / tahun</option>
        </select>
        <button onClick={() => setWindowOnly(!windowOnly)}
          className={cn("px-3 py-1.5 rounded-lg text-sm border transition-colors flex items-center gap-1.5",
            windowOnly ? "bg-green-500/20 text-green-400 border-green-500/40" : "border-[var(--border)] text-[var(--muted-foreground)] hover:text-[var(--foreground)]")}>
          <TrendingUp size={13} /> Buy Window
          {inWindow > 0 && <span className="bg-green-500/30 text-green-400 text-xs px-1.5 py-0.5 rounded-full">{inWindow}</span>}
        </button>
        <span className="ml-auto text-xs text-[var(--muted-foreground)]">{displayed.length} saham</span>
      </div>

      {/* Table */}
      {loading ? (
        <div className="space-y-1">
          {Array.from({ length: 10 }).map((_, i) => <div key={i} className="h-9 bg-[var(--card)] rounded border border-[var(--border)] animate-pulse" />)}
        </div>
      ) : displayed.length === 0 ? (
        <div className="text-center py-10 text-[var(--muted-foreground)]">Tidak ada prediksi</div>
      ) : (
        <div className="bg-[var(--card)] border border-[var(--border)] rounded-xl overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-[var(--border)] text-xs text-[var(--muted-foreground)] uppercase">
                <th className="px-3 py-2 text-left w-6"></th>
                <th className="px-3 py-2 text-left">Saham</th>
                <th className="px-3 py-2 text-right cursor-pointer select-none"
                  onClick={() => handleSort("days_until")}>
                  <span className="flex items-center justify-end gap-0.5">
                    Ex-Date <SortIcon col="days_until" sortKey={sortKey} sortDir={sortDir} />
                  </span>
                </th>
                <th className="px-3 py-2 text-right cursor-pointer select-none hidden sm:table-cell"
                  onClick={() => handleSort("div_yield")}>
                  <span className="flex items-center justify-end gap-0.5">
                    Yield/thn <SortIcon col="div_yield" sortKey={sortKey} sortDir={sortDir} />
                  </span>
                </th>
                <th className="px-3 py-2 text-right cursor-pointer select-none hidden md:table-cell"
                  onClick={() => handleSort("estimated_amount")}>
                  <span className="flex items-center justify-end gap-0.5">
                    Est. Dividen <SortIcon col="estimated_amount" sortKey={sortKey} sortDir={sortDir} />
                  </span>
                </th>
                <th className="px-3 py-2 text-center cursor-pointer select-none hidden md:table-cell"
                  onClick={() => handleSort("confidence")}>
                  <span className="flex items-center justify-center gap-0.5">
                    Keyakinan <SortIcon col="confidence" sortKey={sortKey} sortDir={sortDir} />
                  </span>
                </th>
                <th className="px-3 py-2 text-center cursor-pointer select-none hidden lg:table-cell"
                  onClick={() => handleSort("frequency_per_year")}>
                  <span className="flex items-center justify-center gap-0.5">
                    Freq <SortIcon col="frequency_per_year" sortKey={sortKey} sortDir={sortDir} />
                  </span>
                </th>
              </tr>
            </thead>
            <tbody>
              {displayed.map((p, i) => {
                const isWindow = p.in_buy_window;
                const isUrgent = p.days_until >= 0 && p.days_until <= 14;
                return (
                  <tr key={`${p.ticker}-${p.slot}`}
                    className={cn("border-b border-[var(--border)] last:border-0 hover:bg-[var(--muted)] transition-colors",
                      isWindow ? "bg-green-500/5" : "")}>
                    <td className="px-3 py-2 w-6">
                      {isWindow && <TrendingUp size={13} className="text-green-400" />}
                    </td>
                    <td className="px-3 py-2">
                      <Link href={`/chart/${p.ticker}`}
                        className="font-mono font-bold text-[var(--accent-foreground)] hover:underline">
                        {p.ticker}
                      </Link>
                      <span className="ml-2 text-xs text-[var(--muted-foreground)]">
                        ±{p.std_days}h · {p.years_of_data}y
                      </span>
                    </td>
                    <td className="px-3 py-2 text-right">
                      <div className={cn("font-medium tabular-nums", isUrgent ? "text-orange-400" : "")}>
                        {formatDateShort(p.predicted_ex_date)}
                      </div>
                      <div className="text-xs text-[var(--muted-foreground)]">
                        {p.days_until < 0 ? `${Math.abs(p.days_until)}h lalu` : `${p.days_until}h lagi`}
                      </div>
                    </td>
                    <td className="px-3 py-2 text-right hidden sm:table-cell">
                      {p.div_yield != null
                        ? <span className={cn("font-medium tabular-nums", p.div_yield >= 5 ? "text-green-400" : p.div_yield >= 2 ? "text-yellow-400" : "")}>
                            {p.div_yield.toFixed(2)}%
                          </span>
                        : <span className="text-[var(--muted-foreground)]">—</span>}
                    </td>
                    <td className="px-3 py-2 text-right hidden md:table-cell">
                      <span className="tabular-nums">Rp {p.estimated_amount.toFixed(0)}</span>
                    </td>
                    <td className="px-3 py-2 text-center hidden md:table-cell">
                      <ConfBadge confidence={p.confidence} />
                    </td>
                    <td className="px-3 py-2 text-center hidden lg:table-cell text-xs text-[var(--muted-foreground)]">
                      {p.frequency_per_year}x
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <p className="text-xs text-[var(--muted-foreground)]">
        Prediksi berdasarkan pola historis. Yield/thn = (est. dividen × frekuensi) ÷ harga terakhir. Bukan rekomendasi investasi.
      </p>
    </div>
  );
}

// ─── Main Page ───────────────────────────────────────────────────────────────

type Tab = "calendar" | "prediction";

export default function CalendarPage() {
  const [tab, setTab] = useState<Tab>("calendar");

  return (
    <div className="space-y-5">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold flex items-center gap-2">
          <CalendarDays size={22} className="text-[var(--accent-foreground)]" />
          CA Calendar
        </h1>
        <p className="text-sm text-[var(--muted-foreground)] mt-0.5">
          Jadwal Aksi Korporasi IDX & Prediksi Dividen
        </p>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 bg-[var(--card)] border border-[var(--border)] rounded-xl p-1 w-fit">
        <button
          onClick={() => setTab("calendar")}
          className={cn(
            "flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors",
            tab === "calendar"
              ? "bg-[var(--accent)] text-[var(--accent-foreground)]"
              : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
          )}>
          <CalendarDays size={14} /> Kalender CA
        </button>
        <button
          onClick={() => setTab("prediction")}
          className={cn(
            "flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors",
            tab === "prediction"
              ? "bg-[var(--accent)] text-[var(--accent-foreground)]"
              : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
          )}>
          <Star size={14} /> Prediksi Dividen
        </button>
      </div>

      {tab === "calendar" ? <CalendarTab /> : <PredictionTab />}
    </div>
  );
}
