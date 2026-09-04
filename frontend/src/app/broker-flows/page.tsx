"use client";

import { Suspense, useEffect, useState, useCallback } from "react";
import { useSearchParams, useRouter } from "next/navigation";
import { api, BrokerFlowSummary, BrokerRow, BrokerFlowTopStocks } from "@/lib/api";
import { cn } from "@/lib/utils";
import Link from "next/link";
import { Search, TrendingUp, TrendingDown, Users, RefreshCw, Calendar, BarChart3 } from "lucide-react";

/* ── helpers ─────────────────────────────────────────────────────────────── */
function fmtVal(v: number): string {
  const abs = Math.abs(v);
  if (abs >= 1e12) return `${(v / 1e12).toFixed(1)}T`;
  if (abs >= 1e9)  return `${(v / 1e9).toFixed(1)}B`;
  if (abs >= 1e6)  return `${(v / 1e6).toFixed(1)}M`;
  return v.toLocaleString("id-ID");
}

function fmtLot(v: number): string {
  if (Math.abs(v) >= 1e6) return `${(v / 1e6).toFixed(1)}M`;
  if (Math.abs(v) >= 1e3) return `${(v / 1e3).toFixed(1)}K`;
  return v.toString();
}

const BROKER_TYPE_COLORS: Record<string, string> = {
  Asing:       "bg-blue-500/20 text-blue-400 border-blue-500/30",
  Lokal:       "bg-slate-500/20 text-slate-300 border-slate-500/30",
  Pemerintah:  "bg-purple-500/20 text-purple-400 border-purple-500/30",
};

/* ── Tab types ───────────────────────────────────────────────────────────── */
type Tab = "stock" | "market";
type Mode = "1d" | "7d" | "range";

/* ── Main component ──────────────────────────────────────────────────────── */
function BrokerFlowsContent() {
  const router       = useRouter();
  const params       = useSearchParams();
  const [tab, setTab] = useState<Tab>((params.get("tab") as Tab) || "stock");

  // Stock tab state
  const [ticker,     setTicker]     = useState(params.get("ticker") || "");
  const [tickerInput, setTickerInput] = useState(params.get("ticker") || "");
  const [mode,       setMode]       = useState<Mode>((params.get("mode") as Mode) || "1d");
  const [startDate,  setStartDate]  = useState(params.get("start") || "");
  const [endDate,    setEndDate]    = useState(params.get("end") || "");
  const [summary,    setSummary]    = useState<BrokerFlowSummary | null>(null);
  const [loading,    setLoading]    = useState(false);
  const [error,      setError]      = useState<string | null>(null);

  // Market tab state
  const [mktMode,    setMktMode]    = useState<Mode>("1d");
  const [mktType,    setMktType]    = useState<string>("Asing");
  const [topStocks,  setTopStocks]  = useState<BrokerFlowTopStocks | null>(null);
  const [mktLoading, setMktLoading] = useState(false);

  const fetchSummary = useCallback(async () => {
    if (!ticker) return;
    setLoading(true);
    setError(null);
    try {
      const p: Record<string, string> = { mode };
      if (mode === "range" && startDate && endDate) {
        p.start_date = startDate;
        p.end_date   = endDate;
      }
      const data = await api.getBrokerFlowSummary(ticker, p as Parameters<typeof api.getBrokerFlowSummary>[1]);
      setSummary(data);
    } catch (e) {
      setError((e as Error).message);
      setSummary(null);
    } finally {
      setLoading(false);
    }
  }, [ticker, mode, startDate, endDate]);

  const fetchTopStocks = useCallback(async () => {
    setMktLoading(true);
    try {
      const data = await api.getBrokerFlowTopStocks({ mode: mktMode, broker_type: mktType, limit: 25 });
      setTopStocks(data);
    } catch { /* ignore */ }
    setMktLoading(false);
  }, [mktMode, mktType]);

  useEffect(() => { if (ticker) fetchSummary(); }, [fetchSummary]);
  useEffect(() => { if (tab === "market") fetchTopStocks(); }, [tab, fetchTopStocks]);

  function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    const t = tickerInput.trim().toUpperCase();
    setTicker(t);
  }

  const netSignColor = (v: number) => v > 0 ? "text-green-400" : v < 0 ? "text-red-400" : "text-slate-400";

  return (
    <div className="min-h-screen bg-[var(--background)] text-[var(--foreground)] p-4 md:p-6">
      <div className="max-w-6xl mx-auto">

        {/* Header */}
        <div className="mb-6">
          <h1 className="text-2xl font-bold flex items-center gap-2">
            <BarChart3 className="w-6 h-6 text-blue-400" />
            Broker Flow (Stockbit)
          </h1>
          <p className="text-sm text-[var(--muted-foreground)] mt-1">
            Data akumulasi/distribusi per broker dari Stockbit — bandarmologi harian
          </p>
        </div>

        {/* Tabs */}
        <div className="flex gap-1 mb-6 bg-[var(--card)] p-1 rounded-lg w-fit border border-[var(--border)]">
          {(["stock", "market"] as Tab[]).map(t => (
            <button key={t} onClick={() => setTab(t)}
              className={cn(
                "px-4 py-1.5 rounded text-sm font-medium transition-colors",
                tab === t ? "bg-blue-600 text-white" : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
              )}>
              {t === "stock" ? "Per Saham" : "Market Overview"}
            </button>
          ))}
        </div>

        {/* ── STOCK TAB ─────────────────────────────────────────────────── */}
        {tab === "stock" && (
          <div>
            {/* Search + Filters */}
            <form onSubmit={handleSearch} className="flex flex-col sm:flex-row gap-3 mb-6">
              <div className="flex gap-2">
                <input
                  value={tickerInput}
                  onChange={e => setTickerInput(e.target.value.toUpperCase())}
                  placeholder="Ticker (cth: BBCA)"
                  className="px-3 py-2 rounded-lg border border-[var(--border)] bg-[var(--card)] text-sm w-32 focus:outline-none focus:border-blue-500"
                />
                <button type="submit"
                  className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm flex items-center gap-1">
                  <Search className="w-4 h-4" /> Cari
                </button>
              </div>

              {/* Mode buttons */}
              <div className="flex gap-1 bg-[var(--card)] border border-[var(--border)] rounded-lg p-1">
                {(["1d", "7d", "range"] as Mode[]).map(m => (
                  <button key={m} type="button" onClick={() => setMode(m)}
                    className={cn(
                      "px-3 py-1 rounded text-xs font-medium transition-colors",
                      mode === m ? "bg-blue-600 text-white" : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
                    )}>
                    {m === "1d" ? "1 Hari" : m === "7d" ? "7 Hari" : "Custom"}
                  </button>
                ))}
              </div>

              {/* Date range inputs */}
              {mode === "range" && (
                <div className="flex gap-2 items-center">
                  <input type="date" value={startDate} onChange={e => setStartDate(e.target.value)}
                    className="px-2 py-1.5 rounded border border-[var(--border)] bg-[var(--card)] text-sm focus:outline-none focus:border-blue-500" />
                  <span className="text-[var(--muted-foreground)] text-sm">—</span>
                  <input type="date" value={endDate} onChange={e => setEndDate(e.target.value)}
                    className="px-2 py-1.5 rounded border border-[var(--border)] bg-[var(--card)] text-sm focus:outline-none focus:border-blue-500" />
                </div>
              )}

              {ticker && (
                <button type="button" onClick={fetchSummary}
                  className="px-3 py-2 border border-[var(--border)] hover:border-blue-500 rounded-lg text-sm flex items-center gap-1 text-[var(--muted-foreground)]">
                  <RefreshCw className="w-3.5 h-3.5" /> Refresh
                </button>
              )}
            </form>

            {loading && (
              <div className="text-center py-16 text-[var(--muted-foreground)]">
                <RefreshCw className="w-6 h-6 mx-auto mb-2 animate-spin" />
                Memuat data...
              </div>
            )}

            {error && (
              <div className="p-4 bg-red-500/10 border border-red-500/30 rounded-lg text-red-400 text-sm">
                {error}
              </div>
            )}

            {!ticker && !loading && (
              <div className="text-center py-16 text-[var(--muted-foreground)]">
                <BarChart3 className="w-12 h-12 mx-auto mb-3 opacity-20" />
                <p>Masukkan ticker saham untuk melihat data broker flow</p>
              </div>
            )}

            {summary && !loading && (
              <div>
                {/* Stock header */}
                <div className="mb-4 p-4 bg-[var(--card)] rounded-xl border border-[var(--border)]">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <h2 className="text-lg font-bold">{summary.ticker}
                        <span className="text-sm font-normal text-[var(--muted-foreground)] ml-2">{summary.stock_name}</span>
                      </h2>
                      <p className="text-xs text-[var(--muted-foreground)] mt-0.5 flex items-center gap-1">
                        <Calendar className="w-3 h-3" />
                        {summary.start_date === summary.end_date
                          ? summary.start_date
                          : `${summary.start_date} — ${summary.end_date}`}
                      </p>
                    </div>
                    <div className="flex gap-4 text-sm">
                      <div className="text-center">
                        <p className="text-xs text-[var(--muted-foreground)]">Net Buyers</p>
                        <p className="font-bold text-green-400">{summary.n_net_buyers}</p>
                      </div>
                      <div className="text-center">
                        <p className="text-xs text-[var(--muted-foreground)]">Net Sellers</p>
                        <p className="font-bold text-red-400">{summary.n_net_sellers}</p>
                      </div>
                    </div>
                  </div>

                  {/* Asing / Lokal / Pemerintah net */}
                  <div className="mt-3 grid grid-cols-3 gap-3">
                    {[
                      { label: "Asing", val: summary.total_asing_net, color: "blue" },
                      { label: "Lokal", val: summary.total_lokal_net, color: "slate" },
                      { label: "Pemerintah", val: summary.total_pem_net, color: "purple" },
                    ].map(({ label, val, color }) => (
                      <div key={label} className={cn(
                        "p-2 rounded-lg border text-center",
                        val > 0 ? "bg-green-500/10 border-green-500/20" :
                        val < 0 ? "bg-red-500/10 border-red-500/20" :
                        "bg-[var(--muted)]/10 border-[var(--border)]"
                      )}>
                        <p className="text-xs text-[var(--muted-foreground)]">{label}</p>
                        <p className={cn("font-bold text-sm", netSignColor(val))}>{fmtVal(val)}</p>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Broker table */}
                <div className="overflow-x-auto rounded-xl border border-[var(--border)]">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-[var(--border)] bg-[var(--muted)]/10">
                        <th className="text-left p-3 font-medium text-[var(--muted-foreground)]">Broker</th>
                        <th className="text-left p-3 font-medium text-[var(--muted-foreground)]">Tipe</th>
                        <th className="text-right p-3 font-medium text-[var(--muted-foreground)]">Net Value</th>
                        <th className="text-right p-3 font-medium text-[var(--muted-foreground)]">Buy Value</th>
                        <th className="text-right p-3 font-medium text-[var(--muted-foreground)]">Sell Value</th>
                        <th className="text-right p-3 font-medium text-[var(--muted-foreground)]">Net Lot</th>
                        <th className="text-right p-3 font-medium text-[var(--muted-foreground)]">Freq B/S</th>
                        <th className="text-right p-3 font-medium text-[var(--muted-foreground)]">Days</th>
                      </tr>
                    </thead>
                    <tbody>
                      {summary.brokers.map((b: BrokerRow, i) => (
                        <tr key={b.broker_code}
                          className={cn(
                            "border-b border-[var(--border)] last:border-0",
                            i % 2 === 0 ? "bg-[var(--card)]" : "bg-[var(--muted)]/5",
                            b.net_value > 0 ? "hover:bg-green-500/5" : "hover:bg-red-500/5"
                          )}>
                          <td className="p-3 font-mono font-bold">{b.broker_code}</td>
                          <td className="p-3">
                            <span className={cn(
                              "px-2 py-0.5 rounded text-xs border",
                              BROKER_TYPE_COLORS[b.broker_type] || "bg-slate-500/20 text-slate-300"
                            )}>
                              {b.broker_type || "—"}
                            </span>
                          </td>
                          <td className={cn("p-3 text-right font-bold", netSignColor(b.net_value))}>
                            {fmtVal(b.net_value)}
                          </td>
                          <td className="p-3 text-right text-green-400/80 text-xs">{fmtVal(b.buy_value)}</td>
                          <td className="p-3 text-right text-red-400/80 text-xs">{fmtVal(b.sell_value)}</td>
                          <td className={cn("p-3 text-right font-mono text-xs", netSignColor(b.net_lot))}>
                            {fmtLot(b.net_lot)}
                          </td>
                          <td className="p-3 text-right text-xs text-[var(--muted-foreground)]">
                            <span className="text-green-400/70">{b.buy_freq.toLocaleString()}</span>
                            {" / "}
                            <span className="text-red-400/70">{b.sell_freq.toLocaleString()}</span>
                          </td>
                          <td className="p-3 text-right text-xs text-[var(--muted-foreground)]">{b.days_active}d</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {summary.brokers.length === 0 && (
                    <div className="p-8 text-center text-[var(--muted-foreground)]">
                      Tidak ada data broker flow untuk {ticker} pada periode ini
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        )}

        {/* ── MARKET TAB ────────────────────────────────────────────────── */}
        {tab === "market" && (
          <div>
            {/* Filters */}
            <div className="flex flex-wrap gap-3 mb-6">
              <div className="flex gap-1 bg-[var(--card)] border border-[var(--border)] rounded-lg p-1">
                {(["1d", "7d"] as Mode[]).map(m => (
                  <button key={m} onClick={() => setMktMode(m)}
                    className={cn(
                      "px-3 py-1 rounded text-xs font-medium transition-colors",
                      mktMode === m ? "bg-blue-600 text-white" : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
                    )}>
                    {m === "1d" ? "1 Hari" : "7 Hari"}
                  </button>
                ))}
              </div>

              <div className="flex gap-1 bg-[var(--card)] border border-[var(--border)] rounded-lg p-1">
                {["Asing", "Lokal", "Pemerintah"].map(t => (
                  <button key={t} onClick={() => setMktType(t)}
                    className={cn(
                      "px-3 py-1 rounded text-xs font-medium transition-colors",
                      mktType === t ? "bg-blue-600 text-white" : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
                    )}>
                    {t}
                  </button>
                ))}
              </div>

              <button onClick={fetchTopStocks}
                className="px-3 py-1.5 border border-[var(--border)] hover:border-blue-500 rounded-lg text-xs flex items-center gap-1 text-[var(--muted-foreground)]">
                <RefreshCw className={cn("w-3.5 h-3.5", mktLoading && "animate-spin")} /> Refresh
              </button>
            </div>

            {mktLoading && (
              <div className="text-center py-16 text-[var(--muted-foreground)]">
                <RefreshCw className="w-6 h-6 mx-auto mb-2 animate-spin" /> Memuat...
              </div>
            )}

            {topStocks && !mktLoading && (
              <div className="grid md:grid-cols-2 gap-6">
                {/* Top Buyers */}
                <div>
                  <h3 className="text-sm font-semibold mb-3 flex items-center gap-2">
                    <TrendingUp className="w-4 h-4 text-green-400" />
                    Top Akumulasi ({mktType}) — {mktMode === "1d" ? "Hari ini" : "7 Hari"}
                  </h3>
                  <div className="rounded-xl border border-[var(--border)] overflow-hidden">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="border-b border-[var(--border)] bg-[var(--muted)]/10">
                          <th className="p-2 text-left text-xs text-[var(--muted-foreground)]">#</th>
                          <th className="p-2 text-left text-xs text-[var(--muted-foreground)]">Ticker</th>
                          <th className="p-2 text-right text-xs text-[var(--muted-foreground)]">Net Buy</th>
                        </tr>
                      </thead>
                      <tbody>
                        {topStocks.top_buy.map((s, i) => (
                          <tr key={s.ticker} className="border-b border-[var(--border)] last:border-0 hover:bg-green-500/5">
                            <td className="p-2 text-xs text-[var(--muted-foreground)]">{i + 1}</td>
                            <td className="p-2">
                              <button onClick={() => { setTab("stock"); setTicker(s.ticker); setTickerInput(s.ticker); }}
                                className="font-bold hover:text-blue-400 transition-colors">{s.ticker}</button>
                            </td>
                            <td className="p-2 text-right font-bold text-green-400">{fmtVal(s.net_value)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* Top Sellers */}
                <div>
                  <h3 className="text-sm font-semibold mb-3 flex items-center gap-2">
                    <TrendingDown className="w-4 h-4 text-red-400" />
                    Top Distribusi ({mktType}) — {mktMode === "1d" ? "Hari ini" : "7 Hari"}
                  </h3>
                  <div className="rounded-xl border border-[var(--border)] overflow-hidden">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="border-b border-[var(--border)] bg-[var(--muted)]/10">
                          <th className="p-2 text-left text-xs text-[var(--muted-foreground)]">#</th>
                          <th className="p-2 text-left text-xs text-[var(--muted-foreground)]">Ticker</th>
                          <th className="p-2 text-right text-xs text-[var(--muted-foreground)]">Net Sell</th>
                        </tr>
                      </thead>
                      <tbody>
                        {topStocks.top_sell.map((s, i) => (
                          <tr key={s.ticker} className="border-b border-[var(--border)] last:border-0 hover:bg-red-500/5">
                            <td className="p-2 text-xs text-[var(--muted-foreground)]">{i + 1}</td>
                            <td className="p-2">
                              <button onClick={() => { setTab("stock"); setTicker(s.ticker); setTickerInput(s.ticker); }}
                                className="font-bold hover:text-blue-400 transition-colors">{s.ticker}</button>
                            </td>
                            <td className="p-2 text-right font-bold text-red-400">{fmtVal(Math.abs(s.net_value))}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export default function BrokerFlowsPage() {
  return (
    <Suspense fallback={
      <div className="min-h-screen flex items-center justify-center">
        <RefreshCw className="w-6 h-6 animate-spin text-[var(--muted-foreground)]" />
      </div>
    }>
      <BrokerFlowsContent />
    </Suspense>
  );
}
