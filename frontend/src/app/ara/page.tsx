"use client";

import { Suspense, useEffect, useState, useCallback } from "react";
import { useSearchParams, useRouter } from "next/navigation";
import {
  api, AraCandidate, AraDateResponse, AraPerformanceDay, AraPerformanceResponse,
} from "@/lib/api";
import { cn } from "@/lib/utils";
import Link from "next/link";
import {
  Zap, TrendingUp, AlertTriangle, RefreshCw, Brain,
  Target, ShieldAlert, ChevronDown, ChevronUp, BarChart2,
} from "lucide-react";
import { DateNavigator } from "@/components/ui/date-navigator";

/* ── helpers ─────────────────────────────────────────────────────────────── */
function fmtPrice(v: number) {
  return `Rp${v.toLocaleString("id-ID")}`;
}

function ConfBadge({ c }: { c: string }) {
  const map: Record<string, string> = {
    high:   "bg-red-500/20 text-red-400 border-red-500/30",
    medium: "bg-yellow-500/20 text-yellow-400 border-yellow-500/30",
    watch:  "bg-slate-500/20 text-slate-300 border-slate-500/30",
  };
  return (
    <span className={cn("px-1.5 py-0.5 rounded text-[10px] font-bold uppercase border", map[c] ?? map.watch)}>
      {c}
    </span>
  );
}

function PrecBadge({ v }: { v: number }) {
  const cls = v >= 25 ? "text-green-400" : v >= 15 ? "text-yellow-400" : "text-red-400";
  return <span className={cn("font-bold", cls)}>{v.toFixed(1)}%</span>;
}

/* ── Expandable row detail ───────────────────────────────────────────────── */
function ScoreRow({ label, val, max, color }: { label: string; val: number; max: number; color: string }) {
  const colors: Record<string, string> = {
    yellow: "bg-yellow-500", blue: "bg-blue-500",
    purple: "bg-purple-500", green: "bg-green-500", orange: "bg-orange-500",
  };
  const pct = Math.min((val / max) * 100, 100);
  return (
    <div className="flex items-center gap-2">
      <span className="text-[10px] text-[var(--muted-foreground)] w-20 shrink-0">{label}</span>
      <div className="flex-1 bg-[var(--muted)]/30 rounded-full h-1">
        <div className={cn("h-1 rounded-full", colors[color] ?? colors.blue)} style={{ width: `${pct}%` }} />
      </div>
      <span className="text-[10px] font-mono text-[var(--muted-foreground)] w-10 text-right">{val}/{max}</span>
    </div>
  );
}

/* ── Signal table row ────────────────────────────────────────────────────── */
function AraRow({ c, rank }: { c: AraCandidate; rank: number }) {
  const [expanded, setExpanded] = useState(false);

  return (
    <>
      <tr className={cn(
        "border-b border-[var(--border)] hover:bg-[var(--muted)]/30 transition-colors",
        c.confidence === "high" ? "bg-red-500/5" : c.confidence === "medium" ? "bg-yellow-500/5" : ""
      )}>
        {/* Saham */}
        <td className="px-3 py-2.5">
          <div className="flex flex-col gap-0.5">
            <div className="flex items-center gap-1.5">
              <span className="text-[var(--muted-foreground)] text-xs w-4 text-center">{rank}</span>
              <Link href={`/chart/${c.ticker}`} className="font-bold hover:text-blue-400 transition-colors">
                {c.ticker}
              </Link>
              {c.has_prepump && (
                <span className="px-1 py-0.5 rounded text-[9px] bg-purple-500/20 text-purple-400 border border-purple-500/30">⚡PP</span>
              )}
              {(c.combo_bonus ?? 0) > 0 && (
                <span className="px-1 py-0.5 rounded text-[9px] bg-orange-500/20 text-orange-400 border border-orange-500/30">combo</span>
              )}
              {c.pattern_a_active && (
                <span className="px-1 py-0.5 rounded text-[9px] bg-blue-500/20 text-blue-400 border border-blue-500/30">PatA</span>
              )}
            </div>
            <span className="text-[10px] text-[var(--muted-foreground)] truncate max-w-[130px] pl-5">{c.stock_name}</span>
          </div>
        </td>

        {/* Score */}
        <td className="px-3 py-2.5 text-right">
          <div className="flex flex-col items-end gap-1">
            <span className={cn(
              "font-bold text-sm",
              c.total_score >= 75 ? "text-red-400" : c.total_score >= 63 ? "text-yellow-400" : "text-[var(--foreground)]"
            )}>
              {c.total_score}
            </span>
            <ConfBadge c={c.confidence} />
          </div>
        </td>

        {/* Naik hari ini */}
        <td className="px-3 py-2.5 text-right">
          <span className={cn(
            "font-bold",
            c.today_gain_pct >= 20 ? "text-red-400" : c.today_gain_pct >= 10 ? "text-yellow-400" : "text-green-400"
          )}>
            +{c.today_gain_pct.toFixed(1)}%
          </span>
        </td>

        {/* ARA target */}
        <td className="px-3 py-2.5 text-right">
          <div className="flex flex-col items-end">
            <span className="font-bold text-orange-400">+{c.ara_limit_pct.toFixed(0)}%</span>
            <span className="text-[10px] text-[var(--muted-foreground)]">{fmtPrice(c.ara_price)}</span>
          </div>
        </td>

        {/* Volume */}
        <td className="px-3 py-2.5 text-right">
          <span className={cn(
            "font-medium",
            c.volume_ratio >= 5 ? "text-blue-400" : c.volume_ratio >= 2 ? "text-blue-300" : "text-[var(--muted-foreground)]"
          )}>
            {c.volume_ratio.toFixed(1)}×
          </span>
        </td>

        {/* Smart Money */}
        <td className="px-3 py-2.5">
          <div className="flex flex-col gap-0.5">
            {c.asing_streak > 0 && (
              <span className={cn(
                "px-1.5 py-0.5 rounded text-[10px] font-semibold border w-fit",
                c.asing_streak >= 5 ? "bg-blue-500/25 text-blue-300 border-blue-500/40" :
                c.asing_streak >= 3 ? "bg-blue-500/15 text-blue-400 border-blue-500/25" :
                "bg-blue-500/10 text-blue-500 border-blue-500/15"
              )}>
                Asing {c.asing_streak}d
              </span>
            )}
            {(c.broksum_hhi ?? 0) >= 0.25 && (
              <span className="px-1.5 py-0.5 rounded text-[10px] bg-emerald-500/15 text-emerald-400 border border-emerald-500/25 w-fit">
                HHI {c.broksum_hhi?.toFixed(2)}
              </span>
            )}
          </div>
        </td>

        {/* Expand */}
        <td className="px-2 py-2.5 text-center">
          <button onClick={() => setExpanded(!expanded)}
            className="text-[var(--muted-foreground)] hover:text-[var(--foreground)] transition-colors">
            {expanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
          </button>
        </td>
      </tr>

      {/* Expanded detail */}
      {expanded && (
        <tr>
          <td colSpan={7} className="bg-[var(--muted)]/30 px-4 py-3">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {/* Score breakdown */}
              <div className="space-y-1.5">
                <p className="text-[10px] text-[var(--muted-foreground)] uppercase font-semibold mb-2">Score Breakdown</p>
                <ScoreRow label="Momentum"    val={c.score_momentum}    max={35} color="yellow" />
                <ScoreRow label="Volume"      val={c.score_volume}      max={15} color="blue" />
                <ScoreRow label="Smart Money" val={c.score_smart_money} max={20} color="purple" />
                <ScoreRow label="Broksum"     val={c.score_broksum ?? 0}max={30} color="orange" />
                <ScoreRow label="Technical"   val={c.score_technical}   max={10} color="green" />
                {(c.combo_bonus ?? 0) > 0 && (
                  <div className="flex items-center gap-2 mt-1 pt-1 border-t border-[var(--border)]">
                    <span className="text-[10px] text-orange-400 w-20">Combo bonus</span>
                    <span className="text-[10px] font-bold text-orange-400">+{c.combo_bonus}</span>
                  </div>
                )}
              </div>
              {/* Detail metrics */}
              <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs">
                {[
                  { label: "Close",            val: fmtPrice(c.close) },
                  { label: "ARA Price",         val: fmtPrice(c.ara_price) },
                  { label: "Consec up days",   val: `${c.consecutive_up_days}d` },
                  { label: "Stretch 3d",        val: `${(c.stretch_3d ?? 0).toFixed(2)}×` },
                  { label: "Broke 20d high",   val: c.broke_20d_high ? "✓ Ya" : "— Tidak" },
                  { label: "% dari 52W high",  val: `${c.pct_from_52w_high.toFixed(1)}%` },
                  { label: "Pattern A",         val: c.pattern_a_active ? `✓ ${c.days_since_ara}d ago` : "— Tidak" },
                  { label: "Pre-pump signal",  val: c.has_prepump ? "✓ Ya" : "— Tidak" },
                ].map(({ label, val }) => (
                  <div key={label} className="flex justify-between">
                    <span className="text-[var(--muted-foreground)]">{label}:</span>
                    <span className="font-medium">{val}</span>
                  </div>
                ))}
              </div>
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

/* ── Performance tab ─────────────────────────────────────────────────────── */
function PerformancePanel() {
  const [data, setData]         = useState<AraPerformanceResponse | null>(null);
  const [loading, setLoading]   = useState(true);
  const [conf, setConf]         = useState("");
  const [days, setDays]         = useState(60);
  const [expanded, setExpanded] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getAraPerformance({ days, confidence: conf || undefined });
      setData(res);
    } catch { /* ignore */ }
    setLoading(false);
  }, [days, conf]);

  useEffect(() => { load(); }, [load]);

  if (loading) return <div className="text-center py-12 text-[var(--muted-foreground)] text-sm">Loading performance...</div>;
  if (!data)   return <div className="text-center py-12 text-[var(--muted-foreground)] text-sm">No data.</div>;

  return (
    <div className="space-y-4">
      {/* Filters */}
      <div className="flex items-center gap-3 flex-wrap">
        <select value={days} onChange={e => setDays(Number(e.target.value))}
          className="px-2 py-1.5 bg-[var(--card)] border border-[var(--border)] rounded text-sm">
          {[30, 60, 90, 120].map(d => <option key={d} value={d}>{d} hari</option>)}
        </select>
        <select value={conf} onChange={e => setConf(e.target.value)}
          className="px-2 py-1.5 bg-[var(--card)] border border-[var(--border)] rounded text-sm">
          <option value="">Semua confidence</option>
          <option value="high">High only</option>
          <option value="medium">Medium only</option>
          <option value="watch">Watch only</option>
        </select>
      </div>

      {/* Overall stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {[
          { label: "Total Signals",  val: data.total_signals.toString() },
          { label: "True Positives", val: data.total_tp.toString() },
          { label: "Precision",      val: `${data.overall_precision}%`, highlight: true },
          { label: "Recall",         val: `${data.overall_recall}%` },
        ].map(({ label, val, highlight }) => (
          <div key={label} className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-3">
            <p className="text-xs text-[var(--muted-foreground)]">{label}</p>
            <p className={cn("text-xl font-bold", highlight ? (
              data.overall_precision >= 20 ? "text-green-400" :
              data.overall_precision >= 12 ? "text-yellow-400" : "text-red-400"
            ) : "")}>{val}</p>
          </div>
        ))}
      </div>

      {/* Per-day table */}
      <div className="rounded-xl border border-[var(--border)] overflow-hidden">
        <table className="w-full text-xs">
          <thead className="bg-[var(--muted)]/60 border-b border-[var(--border)]">
            <tr>
              <th className="text-left px-3 py-2.5 font-semibold text-[var(--muted-foreground)]">Scan Date</th>
              <th className="text-left px-3 py-2.5 font-semibold text-[var(--muted-foreground)]">ARA Date</th>
              <th className="text-right px-3 py-2.5 font-semibold text-[var(--muted-foreground)]">Pred</th>
              <th className="text-right px-3 py-2.5 font-semibold text-[var(--muted-foreground)]">ARA Actual</th>
              <th className="text-right px-3 py-2.5 font-semibold text-[var(--muted-foreground)]">TP</th>
              <th className="text-right px-3 py-2.5 font-semibold text-[var(--muted-foreground)]">FP</th>
              <th className="text-right px-3 py-2.5 font-semibold text-green-400/80">Precision</th>
              <th className="text-right px-3 py-2.5 font-semibold text-blue-400/80">Recall</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border)]">
            {data.by_day.map((r: AraPerformanceDay) => (
              <tr key={r.scan_date}
                onClick={() => setExpanded(expanded === r.scan_date ? null : r.scan_date)}
                className="hover:bg-[var(--muted)]/30 cursor-pointer transition-colors">
                <td className="px-3 py-2">{r.scan_date}</td>
                <td className="px-3 py-2 text-[var(--muted-foreground)]">{r.next_date ?? "—"}</td>
                <td className="px-3 py-2 text-right">{r.total_signals}</td>
                <td className="px-3 py-2 text-right">{r.total_ara_actual}</td>
                <td className="px-3 py-2 text-right font-bold text-green-400">{r.tp}</td>
                <td className="px-3 py-2 text-right text-red-400">{r.fp}</td>
                <td className="px-3 py-2 text-right"><PrecBadge v={r.precision} /></td>
                <td className="px-3 py-2 text-right text-blue-400">{r.recall.toFixed(1)}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <p className="text-xs text-[var(--muted-foreground)]">
        Precision = % prediksi yang benar-benar ARA. Recall = % ARA actual yang berhasil diprediksi.
        Target precision ≥ 18% (MEDIUM+ filter).
      </p>
    </div>
  );
}

/* ── Main page ───────────────────────────────────────────────────────────── */
export default function AraPage() {
  return (
    <Suspense fallback={
      <div className="min-h-screen flex items-center justify-center">
        <RefreshCw className="w-6 h-6 animate-spin text-[var(--muted-foreground)]" />
      </div>
    }>
      <AraContent />
    </Suspense>
  );
}

function AraContent() {
  const searchParams = useSearchParams();
  const router       = useRouter();

  const [activeTab, setActiveTab] = useState<"signals" | "performance">("signals");
  const [data,      setData]      = useState<AraDateResponse | null>(null);
  const [loading,   setLoading]   = useState(true);
  const [error,     setError]     = useState<string | null>(null);
  const [scanDates, setScanDates] = useState<string[]>([]);
  const [scanDate,  setScanDate]  = useState<string>("");
  const [conf,      setConf]      = useState<string>("");
  const [regime, setRegime] = useState<{ is_bullish: boolean; ihsg: number; regime: string } | null>(null);
  const [showAi, setShowAi] = useState(false);
  const [aiAnalysis, setAiAnalysis] = useState<string | null>(null);

  const urlDate = searchParams.get("date") ?? "";
  const urlConf = searchParams.get("confidence") ?? "";

  // Load available scan dates from history
  useEffect(() => {
    api.getAraHistory({ days: 90 }).then(res => {
      const dates = res.history.map(h => h.scan_date);
      setScanDates(dates);
      const initial = urlDate && dates.includes(urlDate) ? urlDate : dates[0] ?? "";
      setScanDate(initial);
    });
    setConf(urlConf);
    // Regime banner
    fetch("/api/v1/signals/risk/portfolio-health")
      .then(r => r.json())
      .then(h => setRegime({ is_bullish: !h.signals_blocked, ihsg: h.ihsg_close ?? 0, regime: h.ihsg_regime ?? "unknown" }))
      .catch(() => null);
  }, []);

  const handleDateChange = useCallback((d: string) => {
    setScanDate(d);
    const params = new URLSearchParams(searchParams.toString());
    if (d) params.set("date", d); else params.delete("date");
    router.push(`?${params.toString()}`);
  }, [searchParams, router]);

  const handleConfChange = useCallback((c: string) => {
    setConf(c);
    const params = new URLSearchParams(searchParams.toString());
    if (c) params.set("confidence", c); else params.delete("confidence");
    router.push(`?${params.toString()}`);
  }, [searchParams, router]);

  const load = useCallback(async () => {
    if (!scanDate) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.getAraByDate(scanDate, conf ? { confidence: conf } : undefined);
      setData(res);
      // Try to get AI analysis from latest cache if same date
      const latest = await api.getAraLatest().catch(() => null);
      if (latest?.scan_date === scanDate) setAiAnalysis(latest.ai_analysis);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Gagal memuat data");
    } finally {
      setLoading(false);
    }
  }, [scanDate, conf]);

  useEffect(() => { if (scanDate) load(); }, [load, scanDate]);

  const candidates = data?.candidates ?? [];
  const high   = candidates.filter(c => c.confidence === "high").length;
  const medium = candidates.filter(c => c.confidence === "medium").length;
  const watch  = candidates.filter(c => c.confidence === "watch").length;

  return (
    <div className="p-4 md:p-6 max-w-7xl mx-auto space-y-4">

      {/* Header */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-xl font-bold flex items-center gap-2">
            <Zap size={20} className="text-orange-400" />
            ARA Detector
          </h1>
          <p className="text-xs text-[var(--muted-foreground)] mt-0.5">
            Kandidat saham berpotensi ARA (Auto Reject Atas) besok
          </p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          {scanDate && scanDates.length > 0 && (
            <DateNavigator
              currentDate={scanDate}
              dates={scanDates}
              onDateChange={handleDateChange}
            />
          )}
          {activeTab === "signals" && (
            <button onClick={load}
              className="flex items-center gap-1.5 px-3 py-1.5 text-xs rounded-lg bg-[var(--muted)] hover:bg-[var(--accent)] transition-colors">
              <RefreshCw size={13} className={loading ? "animate-spin" : ""} />
              Refresh
            </button>
          )}
        </div>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 border-b border-[var(--border)]">
        {([["signals", "Sinyal"], ["performance", "Performance"]] as const).map(([t, label]) => (
          <button key={t} onClick={() => setActiveTab(t)}
            className={cn(
              "px-4 py-2 text-sm font-medium transition-colors border-b-2 -mb-px",
              activeTab === t
                ? "border-orange-400 text-orange-400"
                : "border-transparent text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
            )}>
            {t === "performance" && <BarChart2 size={13} className="inline mr-1.5 -mt-0.5" />}
            {label}
          </button>
        ))}
      </div>

      {/* IHSG Banner */}
      {regime && (
        <div className={cn(
          "flex items-center gap-3 px-4 py-3 rounded-lg border text-sm",
          regime.is_bullish
            ? "bg-green-500/10 border-green-500/30 text-green-300"
            : "bg-red-500/10 border-red-500/30 text-red-300"
        )}>
          {regime.is_bullish ? <TrendingUp size={16} /> : <AlertTriangle size={16} />}
          <span className="font-semibold">IHSG {regime.regime.toUpperCase()}</span>
          <span className="text-[var(--muted-foreground)] text-xs">
            {regime.ihsg.toLocaleString("id-ID", { maximumFractionDigits: 0 })}
          </span>
        </div>
      )}

      {/* ── Performance Tab ──────────────────────────────────────────────── */}
      {activeTab === "performance" && <PerformancePanel />}

      {/* ── Signals Tab ─────────────────────────────────────────────────── */}
      {activeTab === "signals" && (
        <>
          {/* AI Analysis */}
          {aiAnalysis && (
            <div className="p-4 bg-[var(--card)] border border-[var(--border)] rounded-xl">
              <div className="flex items-center justify-between mb-2">
                <h3 className="text-sm font-semibold flex items-center gap-2">
                  <Brain className="w-4 h-4 text-purple-400" /> AI Analysis
                </h3>
                <button onClick={() => setShowAi(!showAi)}
                  className="text-xs text-[var(--muted-foreground)] hover:text-[var(--foreground)]">
                  {showAi ? "Sembunyikan" : "Tampilkan"}
                </button>
              </div>
              {showAi && (
                <div className="text-sm leading-relaxed whitespace-pre-line">{aiAnalysis}</div>
              )}
              <p className="text-xs text-[var(--muted-foreground)] mt-2 flex items-center gap-1">
                <ShieldAlert className="w-3 h-3" />
                Bukan rekomendasi investasi.
              </p>
            </div>
          )}

          {/* Filters + count */}
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-xs text-[var(--muted-foreground)]">Filter:</span>
            {[
              { key: "", label: "Semua" },
              { key: "high",   label: `High (${high})` },
              { key: "medium", label: `Medium (${medium})` },
              { key: "watch",  label: `Watch (${watch})` },
            ].map(({ key, label }) => (
              <button key={key} onClick={() => handleConfChange(key)}
                className={cn(
                  "px-3 py-1 rounded-lg text-xs transition-colors",
                  conf === key
                    ? "bg-orange-500/20 text-orange-400 font-medium border border-orange-500/30"
                    : "bg-[var(--muted)] text-[var(--muted-foreground)] hover:bg-[var(--accent)]/50"
                )}>
                {label}
              </button>
            ))}
            {data && (
              <span className="ml-auto text-xs text-[var(--muted-foreground)]">
                {candidates.length} signal · Telegram: High+Medium saja
              </span>
            )}
          </div>

          {/* Scoring note */}
          <div className="px-3 py-2 rounded-lg bg-[var(--muted)]/40 border border-[var(--border)] text-xs text-[var(--muted-foreground)]">
            <span className="font-medium text-[var(--foreground)]">Scoring v3: </span>
            Momentum (35) + Volume (15) + Smart Money/Asing (20) + Broksum (30) + Technical (10) + Pattern A (20) + Combo bonus (13)
            {" | "}🔴 High ≥75 · 🟡 Medium ≥63 · 👁 Watch ≥50
          </div>

          {/* Error */}
          {error && <div className="text-center py-8 text-red-400 text-sm">{error}</div>}

          {/* Loading */}
          {!error && loading && (
            <div className="text-center py-12 text-[var(--muted-foreground)] text-sm">
              <RefreshCw className="w-5 h-5 mx-auto mb-2 animate-spin" />
              Memuat data ARA...
            </div>
          )}

          {/* Empty */}
          {!error && !loading && candidates.length === 0 && (
            <div className="text-center py-16 text-[var(--muted-foreground)]">
              <Zap className="w-10 h-10 mx-auto mb-3 opacity-20" />
              <p>Tidak ada kandidat ARA untuk tanggal ini</p>
              <p className="text-xs mt-1">Scan jalan setiap hari jam 03:00 WIB</p>
            </div>
          )}

          {/* Table */}
          {!error && !loading && candidates.length > 0 && (
            <div className="overflow-x-auto rounded-xl border border-[var(--border)]">
              <table className="w-full text-xs">
                <thead className="bg-[var(--muted)]/60 border-b border-[var(--border)]">
                  <tr>
                    <th className="text-left px-3 py-2.5 font-semibold text-[var(--muted-foreground)]">Saham</th>
                    <th className="text-right px-3 py-2.5 font-semibold text-[var(--muted-foreground)]">Score</th>
                    <th className="text-right px-3 py-2.5 font-semibold text-[var(--muted-foreground)]">Naik Hari Ini</th>
                    <th className="text-right px-3 py-2.5 font-semibold text-orange-400/80">
                      <div className="flex items-center justify-end gap-1"><Target size={11} /> ARA Target</div>
                    </th>
                    <th className="text-right px-3 py-2.5 font-semibold text-[var(--muted-foreground)]">Volume</th>
                    <th className="px-3 py-2.5 font-semibold text-[var(--muted-foreground)]">Smart Money</th>
                    <th className="w-8"></th>
                  </tr>
                </thead>
                <tbody>
                  {candidates.map((c, i) => (
                    <AraRow key={`${c.ticker}-${c.scan_date}`} c={c} rank={i + 1} />
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  );
}
