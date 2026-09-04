"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, TrendingUp, Zap, ExternalLink } from "lucide-react";
import { cn } from "@/lib/utils";

interface PrepumpHistorySignal {
  id: number;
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
  atr_pct: number | null;
  entry_price: number | null;
  stop_loss: number | null;
  target_1: number | null;
  target_2: number | null;
  has_broken_out: boolean;
  breakout_date: string | null;
  breakout_pct: number | null;
}

interface PrepumpTickerData {
  ticker: string;
  stock_name: string;
  sector: string | null;
  latest_price: number | null;
  latest_date: string | null;
  signals: PrepumpHistorySignal[];
}

function confidenceBadge(c: string) {
  if (c === "strong") return "bg-yellow-500/20 text-yellow-400 border border-yellow-500/30";
  if (c === "moderate") return "bg-blue-500/20 text-blue-400 border border-blue-500/30";
  return "bg-zinc-700/50 text-zinc-400 border border-zinc-600";
}

function fmt(n: number | null, dec = 0) {
  if (n == null) return "-";
  return n.toLocaleString("id-ID", { minimumFractionDigits: dec, maximumFractionDigits: dec });
}

export default function PrepumpTickerPage() {
  const { ticker } = useParams<{ ticker: string }>();
  const [data, setData] = useState<PrepumpTickerData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!ticker) return;
    setLoading(true);
    fetch(`/api/v1/signals/prepump/${ticker.toUpperCase()}`)
      .then(r => { if (!r.ok) throw new Error("Not found"); return r.json(); })
      .then(d => { setData(d); setLoading(false); })
      .catch(e => { setError(e.message); setLoading(false); });
  }, [ticker]);

  if (loading) return (
    <div className="flex items-center justify-center h-64">
      <div className="text-[var(--muted-foreground)] text-sm animate-pulse">Loading...</div>
    </div>
  );

  if (error || !data) return (
    <div className="max-w-4xl mx-auto p-4">
      <Link href="/prepump" className="flex items-center gap-1 text-sm text-[var(--muted-foreground)] hover:text-[var(--foreground)] mb-4">
        <ArrowLeft size={14} /> Kembali
      </Link>
      <p className="text-red-400 text-sm">{error || "Ticker tidak ditemukan"}</p>
    </div>
  );

  return (
    <div className="max-w-4xl mx-auto p-4 space-y-4">
      {/* Header */}
      <div className="flex items-start justify-between">
        <div>
          <Link href="/prepump" className="flex items-center gap-1 text-xs text-[var(--muted-foreground)] hover:text-[var(--foreground)] mb-2">
            <ArrowLeft size={12} /> Pre-pump Signals
          </Link>
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-bold text-[var(--foreground)]">{data.ticker}</h1>
            <Link href={`/chart/${data.ticker}`} className="flex items-center gap-1 text-xs text-[var(--accent-foreground)] hover:underline">
              <ExternalLink size={12} /> Chart
            </Link>
          </div>
          <p className="text-sm text-[var(--muted-foreground)] mt-0.5">{data.stock_name}</p>
          {data.sector && <p className="text-xs text-zinc-500 mt-0.5">{data.sector}</p>}
        </div>
        <div className="text-right">
          {data.latest_price && (
            <>
              <p className="text-xl font-semibold text-[var(--foreground)]">Rp {fmt(data.latest_price)}</p>
              <p className="text-xs text-[var(--muted-foreground)]">{data.latest_date}</p>
            </>
          )}
        </div>
      </div>

      {/* Summary */}
      <div className="grid grid-cols-3 gap-3">
        <div className="bg-[var(--card)] border border-[var(--border)] rounded-lg p-3 text-center">
          <p className="text-lg font-bold text-[var(--foreground)]">{data.signals.length}</p>
          <p className="text-xs text-[var(--muted-foreground)]">Total Sinyal</p>
        </div>
        <div className="bg-[var(--card)] border border-[var(--border)] rounded-lg p-3 text-center">
          <p className="text-lg font-bold text-green-400">
            {data.signals.filter(s => s.has_broken_out).length}
          </p>
          <p className="text-xs text-[var(--muted-foreground)]">Breakout</p>
        </div>
        <div className="bg-[var(--card)] border border-[var(--border)] rounded-lg p-3 text-center">
          <p className="text-lg font-bold text-yellow-400">
            {data.signals.filter(s => s.confidence === "strong").length}
          </p>
          <p className="text-xs text-[var(--muted-foreground)]">Strong</p>
        </div>
      </div>

      {/* Signal list */}
      {data.signals.length === 0 ? (
        <p className="text-sm text-[var(--muted-foreground)] text-center py-8">
          Belum ada sinyal pre-pump untuk {data.ticker}
        </p>
      ) : (
        <div className="space-y-3">
          {data.signals.map(s => (
            <div key={s.id} className={cn(
              "bg-[var(--card)] border rounded-lg p-4 space-y-3",
              s.has_broken_out ? "border-green-500/30" : "border-[var(--border)]"
            )}>
              {/* Row 1: date, confidence, score, breakout */}
              <div className="flex items-center justify-between flex-wrap gap-2">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-medium text-[var(--foreground)]">{s.signal_date}</span>
                  <span className={cn("text-[10px] px-1.5 py-0.5 rounded font-medium uppercase", confidenceBadge(s.confidence))}>
                    {s.confidence}
                  </span>
                  {s.has_broken_out && (
                    <span className="flex items-center gap-0.5 text-[10px] px-1.5 py-0.5 rounded bg-green-500/20 text-green-400 border border-green-500/30">
                      <TrendingUp size={10} /> Breakout {s.breakout_pct != null ? `+${s.breakout_pct.toFixed(1)}%` : ""}
                    </span>
                  )}
                </div>
                <div className="flex items-center gap-1">
                  <Zap size={12} className="text-yellow-400" />
                  <span className="text-sm font-bold text-yellow-400">{s.total_score.toFixed(0)}</span>
                </div>
              </div>

              {/* Row 2: price targets */}
              <div className="grid grid-cols-4 gap-2 text-xs">
                <div>
                  <p className="text-[var(--muted-foreground)]">Entry</p>
                  <p className="font-medium text-[var(--foreground)]">{fmt(s.entry_price)}</p>
                </div>
                <div>
                  <p className="text-[var(--muted-foreground)]">Stop Loss</p>
                  <p className="font-medium text-red-400">{fmt(s.stop_loss)}</p>
                </div>
                <div>
                  <p className="text-[var(--muted-foreground)]">Target 1</p>
                  <p className="font-medium text-green-400">{fmt(s.target_1)}</p>
                </div>
                <div>
                  <p className="text-[var(--muted-foreground)]">Target 2</p>
                  <p className="font-medium text-green-400">{fmt(s.target_2)}</p>
                </div>
              </div>

              {/* Row 3: signal details */}
              <div className="flex flex-wrap gap-2 text-[10px]">
                {s.asing_streak != null && s.asing_streak > 0 && (
                  <span className="px-1.5 py-0.5 rounded bg-blue-500/15 text-blue-400 border border-blue-500/20">
                    Asing {s.asing_streak}d
                  </span>
                )}
                {s.bandar_accdist && (
                  <span className="px-1.5 py-0.5 rounded bg-purple-500/15 text-purple-400 border border-purple-500/20">
                    {s.bandar_accdist}
                  </span>
                )}
                {s.volume_trend && (
                  <span className={cn(
                    "px-1.5 py-0.5 rounded border",
                    s.volume_trend === "rising"
                      ? "bg-green-500/15 text-green-400 border-green-500/20"
                      : "bg-zinc-700/50 text-zinc-400 border-zinc-600"
                  )}>
                    Vol {s.volume_trend}
                  </span>
                )}
                {s.above_ma20 && (
                  <span className="px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-400 border border-emerald-500/20">
                    &gt; MA20
                  </span>
                )}
                {s.atr_pct != null && (
                  <span className="px-1.5 py-0.5 rounded bg-zinc-700/50 text-zinc-400 border border-zinc-600">
                    ATR {s.atr_pct.toFixed(1)}%
                  </span>
                )}
                {s.number_broker_buysell != null && (
                  <span className="px-1.5 py-0.5 rounded bg-zinc-700/50 text-zinc-400 border border-zinc-600">
                    Broker {s.number_broker_buysell > 0 ? "+" : ""}{s.number_broker_buysell}
                  </span>
                )}
              </div>

              {s.has_broken_out && s.breakout_date && (
                <p className="text-xs text-green-400/70">Breakout: {s.breakout_date}</p>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
