"use client";

import { useEffect, useState, useCallback } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import {
  api,
  Stock,
  AccumulationSignal,
  AccumulationHistoryItem,
} from "@/lib/api";
import { cn } from "@/lib/utils";
import { ArrowLeft, TrendingUp, ChevronDown, ChevronUp } from "lucide-react";

function formatNum(n?: number | null) {
  if (n == null) return "-";
  return n.toLocaleString("id-ID");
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

function confBadge(c: string) {
  const map: Record<string, string> = {
    strong: "bg-green-500/20 text-green-400",
    moderate: "bg-yellow-500/20 text-yellow-400",
    watch: "bg-gray-500/20 text-gray-400",
  };
  return (
    <span className={cn("px-1.5 py-0.5 rounded text-[10px] font-bold uppercase", map[c] ?? "bg-gray-500/20 text-gray-400")}>
      {c}
    </span>
  );
}

function SumCard({ label, value, sub, color }: { label: string; value: string; sub?: string; color?: string }) {
  return (
    <div className="bg-[var(--card)] rounded-lg border border-[var(--border)] p-3">
      <p className="text-xs text-[var(--muted-foreground)]">{label}</p>
      <p className={cn("text-lg font-bold", color)}>{value}</p>
      {sub && <p className="text-[10px] text-[var(--muted-foreground)]">{sub}</p>}
    </div>
  );
}

interface MergedSignal extends AccumulationSignal {
  breakout_date?: string | null;
  days_to_breakout?: number | null;
  broke_out?: boolean;
}

export default function ScannerTickerPage() {
  const { ticker } = useParams<{ ticker: string }>();
  const [stock, setStock] = useState<Stock | null>(null);
  const [signals, setSignals] = useState<MergedSignal[]>([]);
  const [loading, setLoading] = useState(true);
  const [expandedId, setExpandedId] = useState<number | null>(null);

  const loadData = useCallback(async () => {
    if (!ticker) return;
    setLoading(true);
    try {
      const [stockData, signalData, historyData] = await Promise.all([
        api.getStock(ticker).catch(() => null),
        api.getAccumulationHistory(ticker),
        api.getAccumulationHistoryList({ ticker, per_page: 200 }).catch(() => null),
      ]);

      setStock(stockData);

      // Build breakout map by signal_date
      const breakoutMap = new Map<string, AccumulationHistoryItem>();
      if (historyData) {
        for (const h of historyData.items) {
          breakoutMap.set(h.signal_date, h);
        }
      }

      // Merge
      const merged: MergedSignal[] = signalData.map((s) => {
        const h = breakoutMap.get(s.signal_date);
        return {
          ...s,
          breakout_date: h?.breakout_date ?? null,
          days_to_breakout: h?.days_to_breakout ?? null,
          broke_out: h?.broke_out ?? false,
        };
      });

      setSignals(merged);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  }, [ticker]);

  useEffect(() => { loadData(); }, [loadData]);

  // Summary stats
  const brokeOutCount = signals.filter((s) => s.broke_out).length;
  const brokeOutRate = signals.length > 0 ? (brokeOutCount / signals.length) * 100 : 0;
  const avgScore = signals.length > 0
    ? signals.reduce((sum, s) => sum + s.total_score, 0) / signals.length
    : 0;
  const avgSpread = signals.length > 0
    ? signals.reduce((sum, s) => sum + (s.ma_spread_pct ?? 0), 0) / signals.length
    : 0;
  const avgDays = signals.filter((s) => s.days_to_breakout != null).length > 0
    ? signals.filter((s) => s.days_to_breakout != null).reduce((sum, s) => sum + (s.days_to_breakout ?? 0), 0) /
      signals.filter((s) => s.days_to_breakout != null).length
    : null;

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-3">
          <button
            onClick={() => window.history.back()}
            className="p-1.5 rounded-lg bg-[var(--card)] border border-[var(--border)] hover:bg-[var(--muted)]"
          >
            <ArrowLeft size={16} />
          </button>
          <div>
            <h1 className="text-2xl font-bold">{ticker} - Accumulation History</h1>
            {stock && (
              <p className="text-sm text-[var(--muted-foreground)]">
                {stock.name} · {stock.sector_name}
                {stock.last_close ? ` · Rp ${formatNum(stock.last_close)}` : ""}
              </p>
            )}
          </div>
        </div>
        <Link
          href={`/chart/${ticker}`}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-600/20 text-blue-400 border border-blue-600/30 text-sm hover:bg-blue-600/30"
        >
          <TrendingUp size={14} /> View Chart
        </Link>
      </div>

      {/* Summary Cards */}
      {!loading && signals.length > 0 && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <SumCard label="Total Signals" value={String(signals.length)} />
          <SumCard
            label="Breakout Rate"
            value={`${brokeOutRate.toFixed(0)}%`}
            sub={`${brokeOutCount} of ${signals.length}`}
            color={brokeOutRate >= 50 ? "text-green-400" : brokeOutRate >= 30 ? "text-yellow-400" : "text-[var(--muted-foreground)]"}
          />
          <SumCard
            label="Avg Score"
            value={avgScore.toFixed(1)}
            color={scoreColor(avgScore)}
          />
          <SumCard
            label="Avg MA Spread"
            value={`${avgSpread.toFixed(1)}%`}
            sub={avgDays != null ? `Avg ${avgDays.toFixed(0)}d to breakout` : "No breakouts yet"}
            color={spreadColor(avgSpread)}
          />
        </div>
      )}

      {/* Signal List */}
      {loading ? (
        <div className="text-center py-12 text-[var(--muted-foreground)]">Loading...</div>
      ) : signals.length === 0 ? (
        <div className="text-center py-12 text-[var(--muted-foreground)]">
          No accumulation signals found for {ticker}.
        </div>
      ) : (
        <div className="space-y-2">
          {signals.map((s) => {
            const expanded = expandedId === s.id;
            const slPct = s.entry_price > 0 ? ((s.entry_price - s.stop_loss) / s.entry_price) * 100 : 0;
            const tpPct = s.entry_price > 0 ? ((s.target_1 - s.entry_price) / s.entry_price) * 100 : 0;

            return (
              <div key={s.id} className="bg-[var(--card)] rounded-xl border border-[var(--border)] overflow-hidden">
                {/* Row header */}
                <div
                  className="p-3 sm:p-4 flex items-center justify-between cursor-pointer hover:bg-[var(--muted)] gap-2 flex-wrap"
                  onClick={() => setExpandedId(expanded ? null : s.id)}
                >
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-sm font-medium text-[var(--muted-foreground)]">{s.signal_date}</span>
                    <span className={cn("text-sm font-bold", scoreColor(s.total_score))}>
                      {s.total_score.toFixed(0)}pts
                    </span>
                    {confBadge(s.confidence)}
                    <span className={cn("text-xs font-medium", spreadColor(s.ma_spread_pct))}>
                      ⊂{s.ma_spread_pct?.toFixed(1)}%
                    </span>
                    {s.consecutive_days >= 5 && (
                      <span className="text-xs text-[var(--muted-foreground)]">{s.consecutive_days}d</span>
                    )}

                    {/* Flags */}
                    {s.is_fresh && (
                      <span className="px-1 py-0.5 rounded text-[9px] font-bold bg-blue-500/20 text-blue-400">FRESH</span>
                    )}
                    {s.above_all_ma && (
                      <span className="px-1 py-0.5 rounded text-[9px] font-bold bg-purple-500/20 text-purple-400">ALL MA</span>
                    )}
                    {s.volume_divergence && (
                      <span className="px-1 py-0.5 rounded text-[9px] font-bold bg-cyan-500/20 text-cyan-400">VOL↑</span>
                    )}
                    {s.also_eod && (
                      <span className="px-1 py-0.5 rounded text-[9px] font-bold bg-orange-500/20 text-orange-400">+EOD</span>
                    )}
                    {s.also_live && (
                      <span className="px-1 py-0.5 rounded text-[9px] font-bold bg-yellow-500/20 text-yellow-400">+LIVE</span>
                    )}

                    {/* Breakout badge */}
                    {s.broke_out ? (
                      <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-green-500/20 text-green-400">
                        BROKE OUT {s.days_to_breakout != null ? `+${s.days_to_breakout}d` : ""}
                      </span>
                    ) : (
                      <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-gray-500/10 text-gray-500">
                        NO BRK
                      </span>
                    )}
                  </div>

                  <div className="flex items-center gap-2 text-xs">
                    <span>E:<span className="font-medium ml-0.5">{formatNum(s.entry_price)}</span></span>
                    <span className="text-red-400">SL:{formatNum(s.stop_loss)}</span>
                    <span className="text-green-400">TP:{formatNum(s.target_1)}</span>
                    {expanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                  </div>
                </div>

                {/* Expanded detail */}
                {expanded && (
                  <div className="border-t border-[var(--border)] p-4 space-y-4">
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                      {/* Trade Plan */}
                      <div>
                        <h4 className="text-xs font-semibold text-[var(--muted-foreground)] uppercase mb-2">Trade Plan</h4>
                        <div className="space-y-1 text-sm">
                          <div className="flex justify-between">
                            <span className="text-[var(--muted-foreground)]">Entry (close)</span>
                            <span className="font-medium">Rp {formatNum(s.entry_price)}</span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-[var(--muted-foreground)]">Stop Loss</span>
                            <span className="text-red-400">Rp {formatNum(s.stop_loss)} ({slPct.toFixed(1)}%)</span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-[var(--muted-foreground)]">Target 1</span>
                            <span className="text-green-400">Rp {formatNum(s.target_1)} (+{tpPct.toFixed(1)}%)</span>
                          </div>
                          <div className="flex justify-between pt-1 border-t border-[var(--border)]">
                            <span className="text-[var(--muted-foreground)]">vs MA20</span>
                            <span className={s.price_to_ma20_pct >= 0 ? "text-green-400" : "text-red-400"}>
                              {s.price_to_ma20_pct >= 0 ? "+" : ""}{s.price_to_ma20_pct?.toFixed(1)}%
                            </span>
                          </div>
                          {s.broke_out && s.breakout_date && (
                            <div className="flex justify-between pt-1">
                              <span className="text-[var(--muted-foreground)]">EOD Buy Signal</span>
                              <span className="text-green-400">{s.breakout_date} (+{s.days_to_breakout}d)</span>
                            </div>
                          )}
                        </div>
                      </div>

                      {/* Technicals */}
                      <div>
                        <h4 className="text-xs font-semibold text-[var(--muted-foreground)] uppercase mb-2">Technicals</h4>
                        <div className="space-y-1 text-sm">
                          <div className="flex justify-between">
                            <span className="text-[var(--muted-foreground)]">MA Spread</span>
                            <span className={spreadColor(s.ma_spread_pct)}>{s.ma_spread_pct?.toFixed(2)}%</span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-[var(--muted-foreground)]">Consol. Days</span>
                            <span>{s.consecutive_days} days</span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-[var(--muted-foreground)]">Volume Ratio</span>
                            <span className={s.volume_ratio > 2 ? "text-yellow-400" : ""}>{s.volume_ratio?.toFixed(2)}x</span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-[var(--muted-foreground)]">ATR</span>
                            <span>{s.atr_pct?.toFixed(1)}%</span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-[var(--muted-foreground)]">Ind. Score</span>
                            <span>{s.indicator_score}/10</span>
                          </div>
                          <div className="flex justify-between pt-1 border-t border-[var(--border)]">
                            <span className="text-[var(--muted-foreground)]">MACD</span>
                            <span className={s.macd_bullish ? "text-green-400" : "text-red-400"}>
                              {s.macd_bullish ? "Bullish" : "Bearish"}
                            </span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-[var(--muted-foreground)]">Stochastic</span>
                            <span className={s.stoch_bullish ? "text-green-400" : "text-red-400"}>
                              {s.stoch_bullish ? "Bullish" : "Bearish"}
                            </span>
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
