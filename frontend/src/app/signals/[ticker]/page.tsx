"use client";

import { useEffect, useState, useCallback } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api, Stock, Signal, MarketCondition, TrackingEntry, AiNews } from "@/lib/api";
import { formatNumber, formatPercent, getScoreBg, getRiskColor, getChangeColor, cn } from "@/lib/utils";
import { getSmartRec } from "@/lib/smartRec";
import { Tooltip } from "@/components/ui/tooltip";
import { ChevronDown, ChevronUp, ArrowLeft, TrendingUp, TrendingDown, Minus, Newspaper, Loader2 } from "lucide-react";

const STRATEGY_TIPS: Record<string, string> = {
  breakout: "Breakout — maks 25 poin\nApakah harga menembus 50d high?\nIni komponen TERPENTING di formula.\n\n25 → BO kuat >7%, konsolidasi ketat, momentum bagus\n22 → BO kuat >7%, kondisi normal\n18 → BO margin 3–7%\n12 → BO tipis <3% (weak breakout)\n 8 → Hampir breakout (dekat 50d high)\n 0 → Tidak ada breakout\n\nBacktest: 50d BO D+5 Win Rate = 53%",
  "growth quality": "Growth Quality — maks 6 poin\nPertumbuhan fundamental vs tahun lalu.\n\n+2 → Earnings growth positif\n+2 → Revenue growth positif\n+2 → ROE > 15%",
  piotroski: "Piotroski F-Score — maks 10 poin\n9 ujian keuangan, masing-masing lulus = +1.\n\nSkor 8–9 → 10/10  keuangan sangat sehat\nSkor 6–7 →  7/10  keuangan baik\nSkor 4–5 →  4/10  cukup\nSkor < 4  →  0/10  banyak ujian gagal",
  "market cap": "Market Cap — maks 8 poin\nUkuran perusahaan berdasarkan nilai pasar.\n\n≥ 50 Triliun → 4/8  Large cap\n10–50 T → 3/8  Mid cap\n 1–10 T → 2/8  Small cap\n  < 1 T → 1/8  Micro cap",
  per: "PER — maks 8 poin\nPrice-to-Earnings = berapa tahun balik modal dari laba.\n\nPER ≤ 10    → 8/8  Sangat murah\nPER 10–15   → 5/8  Murah\nPER 15–25   → 3/8  Wajar\nPER > 25    → 0/8  Mahal",
  pbv: "PBV — maks 8 poin\nPrice-to-Book Value = harga ÷ nilai buku per lembar.\n\nPBV < 1.0   → 8/8  Undervalued\nPBV 1.0–1.5 → 5/8  Fair value\nPBV 1.5–3.0 → 3/8  Moderate\nPBV > 3.0   → 0/8  Premium",
  "combo bonus": "Combo Bonus — maks 15 poin\nBonus pola terbaik dari period validator (konsisten 2015–2024).\n\n15 → ATR<1% + 3d naik + Golden Align Full + 1m momentum  (Score=81.5)\n15 → ATR<1% + 2d naik + Golden Align Full + 1m momentum  (Score=81.5)\n12 → ATR<1% + 3m momentum + RSI>70 + trend alignment    (Score=79.0)\n10 → ATR<1% + consecutive up + 6m momentum\n +8 → 50d BO margin 5–10% + tight + 2d naik",
  trend: "Trend — maks 10 poin\nKekuatan alignment EMA + RSI momentum.\n\n+8 → Golden Align Full: close > EMA5 > EMA10 > EMA20 > EMA50 > EMA200\n+5 → Golden Align: close > EMA20 > EMA50 > EMA200\n+3 → close > EMA20 > EMA50\n+3 → RSI > 70 (momentum kuat)\n+1 → RSI > 60\n+2 → MACD histogram expanding",
  "price action": "Price Action — maks 20 poin\nKualitas pergerakan harga + momentum multi-timeframe.\n\nHarga hari ini:\n+7 → Naik ≥ 7%\n+6 → Naik 5–7%\n+4 → Naik 3–5%\n+1 → Naik < 3%\n\nKonsekutif naik:\n+4 → 3 hari berturut naik\n+3 → 2 hari berturut naik\n+1 → Kemarin naik\n\nMomentum 1 bulan (20 hari):\n+4 → > 10%\n+3 → > 5%\n+1 → > 2%\n\nMomentum 3 bulan (60 hari):\n+4 → > 20%\n+3 → > 10%\n\nMomentum 6 bulan:\n+3 → > 50%\n+2 → > 30%",
  volume: "Volume — maks 10 poin\nvol 2–3× → 7  Strong\nvol 1.5–2× → 6  Above average\nvol 1–1.5× → 5  Normal\nvol 3–5× → 5  High\nvol 5–10× → 2  Excessive\nvol ≥ 10× → 0  Extreme (pump risk)\n+2 OBV trending up",
  "volatility quality": "Volatility Quality — maks 10 poin\nATR = rata-rata naik-turun harian.\nBacktest v6 (17M kombinasi): ATR < 1% ada di 200/200 combo terbaik.\n\nATR < 1%  → 10/10  TERBAIK (ultra-low vol, WR tertinggi)\nATR 1–2%  →  8/10\nATR 2–3%  →  6/10\nATR 3–4%  →  4/10\nATR 4–5%  →  2/10\nATR ≥ 5%  →  0/10",
};
function strategyTip(name: string) {
  return STRATEGY_TIPS[name.toLowerCase().replace(/_/g, " ")] ?? "";
}

function AiNewsSection({ ticker, stockName, signalDate, preloadedSummary, preloadedSentiment }: {
  ticker: string; stockName: string; signalDate: string;
  preloadedSummary?: string | null; preloadedSentiment?: string | null;
}) {
  const [news, setNews] = useState<AiNews | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [fetched, setFetched] = useState(false);

  if (preloadedSummary) {
    const sentiment = preloadedSentiment ?? "";
    const sentimentColor = sentiment === "Positif" ? "text-green-400" : sentiment === "Negatif" ? "text-red-400" : "text-yellow-400";
    return (
      <div className="mt-3 border border-blue-500/20 rounded-lg bg-blue-500/5 p-3 space-y-2">
        <div className="flex items-center gap-2">
          <Newspaper size={13} className="text-blue-400" />
          <span className="text-xs font-medium text-blue-400">Berita AI ({signalDate})</span>
          {sentiment && <span className={`text-[10px] font-medium ml-1 ${sentimentColor}`}>{sentiment}</span>}
          <span className="text-[10px] text-[var(--muted-foreground)] ml-auto">pre-generated</span>
        </div>
        <p className="text-xs text-[var(--foreground)] whitespace-pre-line leading-relaxed">{preloadedSummary}</p>
      </div>
    );
  }

  const fetchNews = async () => {
    if (loading) return;
    setLoading(true); setError("");
    try {
      const data = await api.getAiNews(ticker, { company_name: stockName, signal_date: signalDate });
      setNews(data); setFetched(true);
    } catch (e: any) { setError(e.message ?? "Gagal memuat berita"); }
    finally { setLoading(false); }
  };

  if (!fetched) {
    return (
      <button onClick={fetchNews} disabled={loading}
        className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-600/15 text-blue-400 border border-blue-600/25 text-xs hover:bg-blue-600/25 disabled:opacity-50">
        {loading ? <Loader2 size={13} className="animate-spin" /> : <Newspaper size={13} />}
        {loading ? "Mencari berita..." : "Muat Berita AI"}
      </button>
    );
  }

  if (error) return <p className="text-xs text-red-400">{error}</p>;
  if (!news) return null;
  const sentimentColor = news.sentiment === "Positif" ? "text-green-400" : news.sentiment === "Negatif" ? "text-red-400" : "text-yellow-400";
  return (
    <div className="mt-3 border border-blue-500/20 rounded-lg bg-blue-500/5 p-3 space-y-2">
      <div className="flex items-center gap-2">
        <Newspaper size={13} className="text-blue-400" />
        <span className="text-xs font-medium text-blue-400">Berita AI ({signalDate})</span>
        {news.sentiment && <span className={`text-[10px] font-medium ml-1 ${sentimentColor}`}>{news.sentiment}</span>}
      </div>
      <p className="text-xs text-[var(--foreground)] whitespace-pre-line leading-relaxed">{news.summary}</p>
    </div>
  );
}

function getResultBadge(signal: Signal): { text: string; bg: string } | null {
  if (signal.tracking_status === "active") {
    return { text: "ACTIVE", bg: "bg-blue-500/20 text-blue-400" };
  }
  if (signal.final_result === "win") {
    return { text: "WIN", bg: "bg-green-500/20 text-green-400" };
  }
  if (signal.final_result === "loss") {
    return { text: "LOSS", bg: "bg-red-500/20 text-red-400" };
  }
  if (signal.final_result === "neutral") {
    return { text: "NEUTRAL", bg: "bg-gray-500/20 text-gray-400" };
  }
  return null;
}

export default function SignalHistoryPage() {
  const { ticker } = useParams<{ ticker: string }>();
  const [stock, setStock] = useState<Stock | null>(null);
  const [signals, setSignals] = useState<Signal[]>([]);
  const [loading, setLoading] = useState(true);
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [total, setTotal] = useState(0);
  const [mc, setMc] = useState<MarketCondition | null>(null);

  const loadData = useCallback(async () => {
    if (!ticker) return;
    setLoading(true);
    try {
      const [stockData, sigData] = await Promise.all([
        api.getStock(ticker),
        api.getSignalHistory({ ticker, page, per_page: 20 }),
      ]);
      setStock(stockData);
      setSignals(sigData.items);
      setTotalPages(sigData.pages);
      setTotal(sigData.total);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  }, [ticker, page]);

  useEffect(() => { loadData(); }, [loadData]);
  useEffect(() => { api.getMarketCondition().then(setMc).catch(() => {}); }, []);

  // Compute summary stats
  const filledD5 = signals.flatMap((s) =>
    s.tracking.filter((t) => t.tracking_day === 5 && t.is_filled && t.price_change_pct != null)
  );
  const winCount = filledD5.filter((t) => (t.price_change_pct ?? 0) > 0).length;
  const winRate = filledD5.length > 0 ? (winCount / filledD5.length) * 100 : 0;
  const avgReturn = filledD5.length > 0
    ? filledD5.reduce((sum, t) => sum + (t.price_change_pct ?? 0), 0) / filledD5.length
    : 0;

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-3">
          {/* PERBAIKAN DI SINI: Ganti Link dengan button onClick window.history.back() */}
          <button 
            onClick={() => window.history.back()} 
            className="p-1.5 rounded-lg bg-[var(--card)] border border-[var(--border)] hover:bg-[var(--muted)]"
          >
            <ArrowLeft size={16} />
          </button>
          
          <div>
            <h1 className="text-2xl font-bold">{ticker} - Signal History</h1>
            {stock && <p className="text-sm text-[var(--muted-foreground)]">{stock.name} - {stock.sector_name}</p>}
          </div>
        </div>
        <Link href={`/chart/${ticker}`} className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-600/20 text-blue-400 border border-blue-600/30 text-sm hover:bg-blue-600/30">
          <TrendingUp size={14} /> View Chart
        </Link>
      </div>

      {/* Summary Stats */}
      {total > 0 && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <SumCard label="Total Signals" value={String(total)} />
          <SumCard label="D5 Win Rate" value={formatPercent(winRate)} color={winRate >= 50 ? "text-green-400" : "text-red-400"} />
          <SumCard label="D5 Avg Return" value={formatPercent(avgReturn)} color={avgReturn >= 0 ? "text-green-400" : "text-red-400"} />
          <SumCard label="Page Signals" value={String(signals.length)} />
        </div>
      )}

      {/* Signal List */}
      {loading ? (
        <div className="text-center py-12 text-[var(--muted-foreground)]">Loading signals...</div>
      ) : signals.length === 0 ? (
        <div className="text-center py-12 text-[var(--muted-foreground)]">No signals found for {ticker}.</div>
      ) : (
        <div className="space-y-3">
          {signals.map((s) => {
            const expanded = expandedId === s.id;
            const badge = getResultBadge(s);
            return (
              <div key={s.id} className="bg-[var(--card)] rounded-xl border border-[var(--border)] overflow-hidden">
                {/* Signal header row */}
                <div
                  className="p-4 flex items-center justify-between cursor-pointer hover:bg-[var(--muted)]"
                  onClick={() => setExpandedId(expanded ? null : s.id)}
                >
                  <div className="flex items-center gap-4 flex-wrap">
                    <span className="text-sm font-medium">{s.signal_date}</span>
                    <span className={cn("px-2 py-0.5 rounded text-xs font-bold", getScoreBg(s.total_score))}>
                      Score: {s.total_score.toFixed(0)}
                    </span>
                    <span className="text-xs capitalize">{s.confidence}</span>
                    <span className={cn("px-2 py-0.5 rounded text-xs", getRiskColor(s.risk_level))}>
                      {s.risk_level.replace("_", " ")}
                    </span>
                    {badge && <span className={cn("px-2 py-0.5 rounded text-xs font-medium", badge.bg)}>{badge.text}</span>}
                  </div>
                  <div className="flex items-center gap-2 md:gap-4 text-[10px] md:text-xs">
                    <span>E: <span className="font-medium">{formatNumber(s.entry_price)}</span></span>
                    <span>SL: <span className="text-red-400">{formatNumber(s.stop_loss)}</span></span>
                    <span>TP: <span className="text-green-400">{formatNumber(s.target_1)}</span></span>
                    {expanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                  </div>
                </div>

                {/* Expanded detail */}
                {expanded && (
                  <div className="border-t border-[var(--border)] p-4">
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                      {/* Strategy Breakdown */}
                      <div>
                        <h3 className="font-semibold mb-0.5 text-sm">Strategy Breakdown</h3>
                        <p className="text-[10px] text-[var(--muted-foreground)] mb-2">X/Y = poin didapat / maks · hover nama untuk detail</p>
                        <div className="space-y-2">
                          {s.strategy_details.map((d, i) => {
                            const tip = strategyTip(d.strategy_name);
                            const pct = d.max_score > 0 ? Math.max(0, Math.min(100, (d.score / d.max_score) * 100)) : 0;
                            const isZero = d.score === 0;
                            const isUnavailable = d.description?.toLowerCase().includes("unavailable") || d.description === "No growth signals" || d.description === "Piotroski unavailable";
                            return (
                              <div key={i} className="text-xs">
                                <div className="flex items-center justify-between">
                                  <div className="flex-1">
                                    <Tooltip text={tip || d.strategy_name}>
                                      <span className="font-medium capitalize">{d.strategy_name.replace(/_/g, " ")}</span>
                                    </Tooltip>
                                    <span className="text-[var(--muted-foreground)] ml-1.5 text-[10px]">({d.category})</span>
                                  </div>
                                  <div className="flex items-center gap-2">
                                    <div className="w-20 bg-[var(--border)] rounded-full h-1.5">
                                      <div className={pct === 0 ? "bg-[var(--border)] h-1.5 rounded-full" : "bg-[var(--accent-foreground)] h-1.5 rounded-full"} style={{ width: `${pct}%` }} />
                                    </div>
                                    <span className={cn("w-10 text-right font-mono", isZero ? "text-[var(--muted-foreground)]" : "")}>{d.score}/{d.max_score}</span>
                                  </div>
                                </div>
                                {d.description && (
                                  <p className={cn("text-[10px] mt-0.5 pl-1", isUnavailable ? "text-orange-400/70" : "text-[var(--muted-foreground)]")}>{d.description}</p>
                                )}
                              </div>
                            );
                          })}
                        </div>
                      </div>

                      {/* Tracking + AI News */}
                      <div>
                        <h3 className="font-semibold mb-2 text-sm">Signal Tracking</h3>
                        {s.tracking.length === 0 ? (
                          <p className="text-xs text-[var(--muted-foreground)]">No tracking data yet</p>
                        ) : (
                          <table className="w-full text-xs">
                            <thead>
                              <tr className="border-b border-[var(--border)] text-[var(--muted-foreground)]">
                                <th className="pb-1 text-left">Day</th>
                                <th className="pb-1 text-right">Close</th>
                                <th className="pb-1 text-right">Change</th>
                                <th className="pb-1 text-left pl-2">Rec.</th>
                              </tr>
                            </thead>
                            <tbody>
                              {s.tracking.map((t, idx) => {
                                const prevT = idx > 0 ? s.tracking[idx - 1] : null;
                                const prevPrevT = idx > 1 ? s.tracking[idx - 2] : null;
                                const rec = getSmartRec(t, s, mc, prevT, prevPrevT);
                                return (
                                  <tr key={t.tracking_day} className="border-b border-[var(--border)]">
                                    <td className="py-1">D+{t.tracking_day}</td>
                                    <td className="py-1 text-right">{t.is_filled ? formatNumber(t.close_price ?? 0) : "-"}</td>
                                    <td className={cn("py-1 text-right", t.is_filled ? getChangeColor(t.price_change_pct ?? 0) : "")}>
                                      {t.is_filled ? formatPercent(t.price_change_pct) : "-"}
                                    </td>
                                    <td className={cn("py-1 pl-2 text-[10px]", rec.color)}>{rec.text}</td>
                                  </tr>
                                );
                              })}
                            </tbody>
                          </table>
                        )}
                        <div className="mt-3 text-xs space-y-1 text-[var(--muted-foreground)]">
                          <p>Entry <span className="font-medium text-[var(--foreground)]">{formatNumber(s.entry_price)}</span> | SL <span className="text-red-400">{formatNumber(s.stop_loss)}</span> | TP1 <span className="text-green-400">{formatNumber(s.target_1)}</span>{s.target_2 ? <> | TP2 <span className="text-green-400">{formatNumber(s.target_2)}</span></> : null} | R:R {s.risk_reward_ratio?.toFixed(2) ?? "N/A"}</p>
                          <p>Status: <span className="capitalize font-medium text-[var(--foreground)]">{s.tracking_status}</span>{s.final_result ? ` — ${s.final_result}` : ""}</p>
                        </div>
                        <AiNewsSection
                          ticker={ticker}
                          stockName={stock?.name ?? ticker}
                          signalDate={s.signal_date}
                          preloadedSummary={s.news_summary}
                          preloadedSentiment={s.news_sentiment}
                        />
                      </div>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex items-center justify-center gap-2">
          <button disabled={page <= 1} onClick={() => setPage(page - 1)} className="px-3 py-1.5 rounded bg-[var(--card)] border border-[var(--border)] text-sm disabled:opacity-30">
            Prev
          </button>
          <span className="text-sm text-[var(--muted-foreground)]">Page {page} of {totalPages}</span>
          <button disabled={page >= totalPages} onClick={() => setPage(page + 1)} className="px-3 py-1.5 rounded bg-[var(--card)] border border-[var(--border)] text-sm disabled:opacity-30">
            Next
          </button>
        </div>
      )}
    </div>
  );
}

function SumCard({ label, value, color }: { label: string; value: string; color?: string }) {
  return (
    <div className="bg-[var(--card)] rounded-lg border border-[var(--border)] p-3">
      <p className="text-xs text-[var(--muted-foreground)]">{label}</p>
      <p className={cn("text-lg font-bold", color)}>{value}</p>
    </div>
  );
}