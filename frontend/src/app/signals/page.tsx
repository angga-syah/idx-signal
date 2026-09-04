"use client";

import { Suspense, useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { useSearchParams, useRouter } from "next/navigation";
import { api, Signal, Sector, PaginatedResponse, MarketCondition, TrackingEntry, AiNews } from "@/lib/api";
import { formatNumber, formatPercent, getScoreBg, getRiskColor, getChangeColor, cn, exportToCSV } from "@/lib/utils";
import { getSmartRec } from "@/lib/smartRec";
import { Download, ChevronDown, ChevronUp, Filter, History, TrendingUp, TrendingDown, Minus, Newspaper, ExternalLink, Loader2 } from "lucide-react";
import { DateNavigator } from "@/components/ui/date-navigator";
import { Tooltip } from "@/components/ui/tooltip";

export default function SignalsPage() {
  return (
    <Suspense fallback={<div className="text-center py-12 text-[var(--muted-foreground)]">Loading signals...</div>}>
      <SignalsContent />
    </Suspense>
  );
}

function SignalsContent() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const [signals, setSignals] = useState<PaginatedResponse<Signal> | null>(null);
  const [sectors, setSectors] = useState<Sector[]>([]);
  const [signalDates, setSignalDates] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [showFilters, setShowFilters] = useState(false);
  const [marketCondition, setMarketCondition] = useState<MarketCondition | null>(null);

  // Filters - read initial date from URL
  const urlDate = searchParams.get("date") ?? "";
  const [signalDate, setSignalDateState] = useState(urlDate);
  const [minScore, setMinScore] = useState(0);
  const [riskLevel, setRiskLevel] = useState("");
  const [sectorId, setSectorId] = useState("");
  const [mcCategory, setMcCategory] = useState("");
  const [confidence, setConfidence] = useState("");
  const [page, setPage] = useState(1);

  // Sync date to URL
  const setSignalDate = (d: string) => {
    setSignalDateState(d);
    const params = new URLSearchParams(searchParams.toString());
    if (d) params.set("date", d); else params.delete("date");
    router.replace(`/signals?${params.toString()}`, { scroll: false });
  };

  // Load signal dates + market condition on mount
  useEffect(() => {
    api.getSignalDates().then((dates) => {
      setSignalDates(dates);
      if (dates.length && !urlDate) setSignalDate(dates[0]);
    }).catch(console.error);
    api.getMarketCondition().then(setMarketCondition).catch(console.error);
  }, []);

  const loadSignals = useCallback(async () => {
    if (!signalDate && !signalDates.length) return; // Wait for date to be set
    setLoading(true);
    try {
      const [sigs, secs] = await Promise.all([
        api.getSignals({
          signal_date: signalDate || undefined,
          min_score: minScore || undefined,
          risk_level: riskLevel || undefined,
          sector_id: sectorId ? Number(sectorId) : undefined,
          market_cap_category: mcCategory || undefined,
          confidence: confidence || undefined,
          page,
          per_page: 50,
        }),
        sectors.length ? Promise.resolve(sectors) : api.getSectors(),
      ]);
      setSignals(sigs);
      if (!sectors.length) setSectors(secs as Sector[]);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  }, [signalDate, signalDates.length, minScore, riskLevel, sectorId, mcCategory, confidence, page, sectors.length]);

  useEffect(() => { loadSignals(); }, [loadSignals]);

  const exportToExcel = () => {
    if (!signals?.items.length) return;
    const data = signals.items.map((s, i) => ({
      Rank: i + 1,
      Ticker: s.ticker,
      Name: s.stock_name,
      Sector: s.sector_name,
      Score: s.total_score,
      Technical: s.technical_score,
      Fundamental: s.fundamental_score,
      Confidence: s.confidence,
      Risk: s.risk_level,
      "Market Cap": s.market_cap_display ?? "N/A",
      Open: s.open_price,
      Close: s.close_price,
      Volume: s.volume_on_date,
      Entry: s.entry_price,
      "Stop Loss": s.stop_loss,
      "Target 1": s.target_1,
      "Target 2": s.target_2,
      "RR": s.risk_reward_ratio,
    }));
    exportToCSV(data as Record<string, unknown>[], `buy_signals_${signalDate || "latest"}.csv`);
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <h1 className="text-2xl font-bold">Buy Signals</h1>
        <div className="flex items-center gap-2">
          <button onClick={() => setShowFilters(!showFilters)} className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[var(--card)] border border-[var(--border)] text-sm hover:bg-[var(--muted)]">
            <Filter size={14} /> Filters
          </button>
          <button onClick={exportToExcel} className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-green-600/20 text-green-400 border border-green-600/30 text-sm hover:bg-green-600/30">
            <Download size={14} /> Export Excel
          </button>
        </div>
      </div>

      {/* Date Navigation */}
      {signalDates.length > 0 && (
        <DateNavigator
          currentDate={signalDate}
          dates={signalDates}
          onDateChange={(d) => { setSignalDate(d); setPage(1); }}
        />
      )}

      {/* Market Condition Banner */}
      {marketCondition && <MarketConditionBanner mc={marketCondition} />}

      {/* Filters */}
      {showFilters && (
        <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-4 grid grid-cols-2 md:grid-cols-5 gap-3">
          <div>
            <label className="text-xs text-[var(--muted-foreground)]">Min Score</label>
            <input type="number" min={0} max={100} value={minScore} onChange={(e) => { setMinScore(Number(e.target.value)); setPage(1); }} className="w-full mt-1 px-2 py-1.5 bg-[var(--muted)] border border-[var(--border)] rounded text-sm" />
          </div>
          <div>
            <label className="text-xs text-[var(--muted-foreground)]">Confidence</label>
            <select value={confidence} onChange={(e) => { setConfidence(e.target.value); setPage(1); }} className="w-full mt-1 px-2 py-1.5 bg-[var(--muted)] border border-[var(--border)] rounded text-sm">
              <option value="">All</option>
              <option value="strong">Strong</option>
              <option value="moderate">Moderate</option>
              <option value="weak">Weak</option>
            </select>
          </div>
          <div>
            <label className="text-xs text-[var(--muted-foreground)]">Risk Level</label>
            <select value={riskLevel} onChange={(e) => { setRiskLevel(e.target.value); setPage(1); }} className="w-full mt-1 px-2 py-1.5 bg-[var(--muted)] border border-[var(--border)] rounded text-sm">
              <option value="">All</option>
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="very_high">Very High</option>
            </select>
          </div>
          <div>
            <label className="text-xs text-[var(--muted-foreground)]">Sector</label>
            <select value={sectorId} onChange={(e) => { setSectorId(e.target.value); setPage(1); }} className="w-full mt-1 px-2 py-1.5 bg-[var(--muted)] border border-[var(--border)] rounded text-sm">
              <option value="">All Sectors</option>
              {sectors.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </div>
          <div>
            <label className="text-xs text-[var(--muted-foreground)]">Market Cap</label>
            <select value={mcCategory} onChange={(e) => { setMcCategory(e.target.value); setPage(1); }} className="w-full mt-1 px-2 py-1.5 bg-[var(--muted)] border border-[var(--border)] rounded text-sm">
              <option value="">All</option>
              <option value="large">Large (&gt;50T)</option>
              <option value="mid">Mid (10-50T)</option>
              <option value="small">Small (1-10T)</option>
              <option value="micro">Micro (&lt;1T)</option>
            </select>
          </div>
        </div>
      )}

      {/* Results */}
      {loading ? (
        <div className="text-center py-12 text-[var(--muted-foreground)]">Loading signals...</div>
      ) : !signals?.items.length ? (
        <div className="text-center py-12 text-[var(--muted-foreground)]">No signals found. Run data fetch and signal generation first.</div>
      ) : (
        <>
          <div className="text-sm text-[var(--muted-foreground)]">{signals.total} signals found</div>

          {/* Mobile card layout */}
          <div className="md:hidden space-y-2">
            {signals.items.map((s, i) => (
              <div key={s.id} className="bg-[var(--card)] rounded-xl border border-[var(--border)] overflow-hidden">
                <div className="p-3 cursor-pointer" onClick={() => setExpandedId(expandedId === s.id ? null : s.id)}>
                  <div className="flex items-center justify-between mb-1.5">
                    <div className="flex items-center gap-2">
                      <Link href={`/chart/${s.ticker}`} className="text-[var(--accent-foreground)] font-bold text-sm" onClick={(e) => e.stopPropagation()}>
                        {s.ticker}
                      </Link>
                      <Link href={`/signals/${s.ticker}`} className="text-[var(--muted-foreground)]" onClick={(e) => e.stopPropagation()}>
                        <History size={12} />
                      </Link>
                      <span className={cn("px-1.5 py-0.5 rounded text-xs font-bold", getScoreBg(s.total_score))}>
                        {s.total_score.toFixed(0)}
                      </span>
                      <span className="text-[10px] capitalize text-[var(--muted-foreground)]">{s.confidence}</span>
                      <span className={cn("px-1.5 py-0.5 rounded text-[10px]", getRiskColor(s.risk_level))}>
                        {s.risk_level.replace("_", " ")}
                      </span>
                    </div>
                    {expandedId === s.id ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                  </div>
                  <p className="text-xs text-[var(--muted-foreground)] truncate mb-1.5">{s.stock_name} - {s.sector_name}</p>
                  <div className="flex items-center gap-3 text-xs">
                    <span>Entry: <span className="font-medium">{formatNumber(s.entry_price)}</span></span>
                    <span>SL: <span className="text-red-400">{formatNumber(s.stop_loss)}</span></span>
                    <span>TP: <span className="text-green-400">{formatNumber(s.target_1)}</span></span>
                  </div>
                </div>
                {expandedId === s.id && (
                  <div className="border-t border-[var(--border)] p-3">
                    <div className="grid grid-cols-3 gap-2 text-xs mb-3">
                      <div><span className="text-[var(--muted-foreground)]">Close</span><br/>{formatNumber(s.close_price)}</div>
                      <div><span className="text-[var(--muted-foreground)]">Volume</span><br/>{formatNumber(s.volume_on_date ?? 0)}</div>
                      <div><span className="text-[var(--muted-foreground)]">MCap</span><br/>{s.market_cap_display ?? "N/A"}</div>
                    </div>
                    <SignalDetail signal={s} mc={marketCondition} />
                  </div>
                )}
              </div>
            ))}
          </div>

          {/* Desktop table */}
          <div className="hidden md:block bg-[var(--card)] rounded-xl border border-[var(--border)] overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--border)] text-[var(--muted-foreground)]">
                  <th className="p-3 text-left">#</th>
                  <th className="p-3 text-left">Ticker</th>
                  <th className="p-3 text-left">Name</th>
                  <th className="p-3 text-left min-w-[160px]">Sector</th>
                  <th className="p-3 text-center">
                    <Tooltip text={"Skor total sinyal. Gabungan teknikal + fundamental.\nMaks teknikal: 85 poin\nMaks fundamental: 40 poin\n\n50 – 59 → Weak, perlu seleksi ketat\n60 – 69 → Moderate\n   Backtest D+5 Win Rate = 59.8%\n70 – 84 → Strong\n   Backtest D+5 Win Rate = 66.8%\n≥ 85 → Sangat kuat (jarang terjadi)"}>Score</Tooltip>
                  </th>
                  <th className="p-3 text-center">
                    <Tooltip text={"Tingkat keyakinan sinyal.\n\nStrong (skor ≥ 60)\n→ sinyal terkuat, konfirmasi baik\n\nModerate (skor 50–59)\n→ layak dipertimbangkan\n\nWeak (skor < 50)\n→ sinyal lemah, seleksi ketat"}>Confidence</Tooltip>
                  </th>
                  <th className="p-3 text-center">
                    <Tooltip text={"Level risiko berdasarkan ukuran perusahaan,\nvolatilitas, dan kondisi fundamental.\n\nLow → saham besar + fundamental kuat\nlebih aman, cocok pemula\n\nMedium → seimbang\n\nHigh → saham kecil atau fundamental lemah\npotensi naik besar, SL wajib ketat\n\nVery High → sangat spekulatif\nhanya untuk trader berpengalaman"}>Risk</Tooltip>
                  </th>
                  <th className="p-3 text-right min-w-[100px]">
                    <Tooltip text={"Nilai total perusahaan = harga × jumlah saham.\n\n> 50 Triliun → Large Cap (blue chip)\nlikuid, stabil, cocok pemula\n\n10 – 50 T → Mid Cap\nseimbang antara stabilitas & potensi\n\n1 – 10 T → Small Cap\nlebih spekulatif, potensi lebih besar\n\n< 1 Triliun → Micro Cap\nsangat spekulatif, spread lebar\npotensi naik ratusan persen tapi berisiko"}>Market Cap</Tooltip>
                  </th>
                  <th className="p-3 text-right">
                    <Tooltip text={"Harga pembukaan saham hari sinyal\n(harga pertama saat pasar buka jam 09:00).\n\nBerguna untuk melihat gap antara\nharga buka dan harga close."}>Open</Tooltip>
                  </th>
                  <th className="p-3 text-right">
                    <Tooltip text={"Harga penutupan hari sinyal.\n\nIni adalah harga entry yang disarankan.\nBeli di harga close hari ini lebih baik\ndari order besok pagi karena gap\ndi pagi hari rata-rata memangkas +3%\ndari potensi keuntungan."}>Close</Tooltip>
                  </th>
                  <th className="p-3 text-right">
                    <Tooltip text={"Jumlah lot yang diperdagangkan hari ini.\n1 lot = 100 lembar saham.\n\nVolume besar + harga naik\n→ banyak pembeli, konfirmasi kuat ✓\n\nVolume kecil + harga naik\n→ kurang konfirmasi, hati-hati ⚠"}>Volume</Tooltip>
                  </th>
                  <th className="p-3 text-right">
                    <Tooltip text={"Harga masuk yang disarankan.\n= harga close hari sinyal\n\nKenapa close?\nBacktest membuktikan beli di harga\nclose hari sinyal lebih baik dari\nbeli besok pagi. Gap pagi hari\nrata-rata memangkas +3% return."}>Entry</Tooltip>
                  </th>
                  <th className="p-3 text-right">
                    <Tooltip text={"Stop Loss — batas harga di mana kamu\nharus jual untuk membatasi kerugian.\n\nJika harga turun ke level ini → JUAL!\nJangan tahan dengan harapan naik lagi.\n\nDihitung dari volatilitas saham (ATR).\nPatuhi SL = modal terlindungi."}>SL</Tooltip>
                  </th>
                  <th className="p-3 text-right">
                    <Tooltip text={"Target harga profit pertama.\n(sekitar +15–25% dari harga entry)\n\nBoleh partial sell di sini:\njual sebagian, biarkan sisanya jalan.\n\nSetelah harga capai target,\ngeser SL ke harga entry supaya\nmodal sudah aman meski harga balik."}>Target</Tooltip>
                  </th>
                  <th className="p-3 text-center">Detail</th>
                </tr>
              </thead>
              <tbody>
                {signals.items.map((s, i) => (
                  <>
                    <tr key={s.id} className="border-b border-[var(--border)] hover:bg-[var(--muted)] cursor-pointer whitespace-nowrap" onClick={() => setExpandedId(expandedId === s.id ? null : s.id)}>
                      <td className="p-3">{(page - 1) * 50 + i + 1}</td>
                      <td className="p-3">
                        <div className="flex items-center gap-1.5">
                          <Link href={`/chart/${s.ticker}`} className="text-[var(--accent-foreground)] hover:underline font-medium" onClick={(e) => e.stopPropagation()}>
                            {s.ticker}
                          </Link>
                          <Link href={`/signals/${s.ticker}`} className="text-[var(--muted-foreground)] hover:text-blue-400" onClick={(e) => e.stopPropagation()} title="Signal History">
                            <History size={12} />
                          </Link>
                        </div>
                      </td>
                      <td className="p-3 max-w-[200px] truncate">{s.stock_name}</td>
                      <td className="p-3 text-xs whitespace-nowrap">{s.sector_name}</td>
                      <td className="p-3 text-center">
                        <span className={cn("px-2 py-0.5 rounded text-xs font-bold", getScoreBg(s.total_score))}>
                          {s.total_score.toFixed(0)}
                        </span>
                      </td>
                      <td className="p-3 text-center capitalize text-xs">{s.confidence}</td>
                      <td className="p-3 text-center">
                        <span className={cn("px-2 py-0.5 rounded text-xs", getRiskColor(s.risk_level))}>
                          {s.risk_level.replace("_", " ")}
                        </span>
                      </td>
                      <td className="p-3 text-right text-xs whitespace-nowrap">{s.market_cap_display ?? "N/A"}</td>
                      <td className="p-3 text-right">{formatNumber(s.open_price ?? 0)}</td>
                      <td className="p-3 text-right">{formatNumber(s.close_price)}</td>
                      <td className="p-3 text-right text-xs">{formatNumber(s.volume_on_date ?? 0)}</td>
                      <td className="p-3 text-right font-medium">{formatNumber(s.entry_price)}</td>
                      <td className="p-3 text-right text-red-400">{formatNumber(s.stop_loss)}</td>
                      <td className="p-3 text-right text-green-400">{formatNumber(s.target_1)}</td>
                      <td className="p-3 text-center">
                        {expandedId === s.id ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                      </td>
                    </tr>
                    {expandedId === s.id && (
                      <tr key={`${s.id}-detail`} className="bg-[var(--muted)]">
                        <td colSpan={15} className="p-4">
                          <SignalDetail signal={s} mc={marketCondition} />
                        </td>
                      </tr>
                    )}
                  </>
                ))}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          {signals.pages > 1 && (
            <div className="flex items-center justify-center gap-2">
              <button disabled={page <= 1} onClick={() => setPage(page - 1)} className="px-3 py-1.5 rounded bg-[var(--card)] border border-[var(--border)] text-sm disabled:opacity-30">
                Prev
              </button>
              <span className="text-sm text-[var(--muted-foreground)]">Page {page} of {signals.pages}</span>
              <button disabled={page >= signals.pages} onClick={() => setPage(page + 1)} className="px-3 py-1.5 rounded bg-[var(--card)] border border-[var(--border)] text-sm disabled:opacity-30">
                Next
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}

// ── Strategy tooltip content map ──────────────────────────────────────────
const STRATEGY_TIPS: Record<string, string> = {
  breakout:
    "Breakout — maks 25 poin\nApakah harga menembus 50d high?\nIni komponen TERPENTING di formula.\n\n25 → BO kuat >7%, konsolidasi ketat, momentum bagus\n22 → BO kuat >7%, kondisi normal\n18 → BO margin 3–7%\n12 → BO tipis <3% (weak breakout)\n 8 → Hampir breakout (dekat 50d high)\n 0 → Tidak ada breakout\n\nBacktest: 50d BO D+5 Win Rate = 53%",

  "growth quality":
    "Growth Quality — maks 6 poin\nPertumbuhan fundamental vs tahun lalu.\n\n+2 → Earnings growth positif\n+2 → Revenue growth positif\n+2 → ROE > 15%\n\nContoh:\n6/6 = laba naik + pendapatan naik + ROE>15%\n4/6 = laba naik + ROE>15%, pendapatan flat\n0/6 = tidak ada data atau semua flat/turun",

  piotroski:
    "Piotroski F-Score — maks 10 poin\n9 ujian keuangan, masing-masing lulus = +1.\n\nSkor 8–9 → 10/10  keuangan sangat sehat\nSkor 6–7 →  7/10  keuangan baik\nSkor 4–5 →  4/10  cukup\nSkor < 4  →  0/10  banyak ujian gagal\nN/A       →  0/10  laporan keuangan tidak tersedia\n\n9 ujian: laba positif, OCF positif, ROA naik,\nOCF>laba, leverage turun, current ratio naik,\ntidak dilusi, gross margin naik, asset turnover naik",

  "market cap":
    "Market Cap — maks 8 poin\nUkuran perusahaan berdasarkan nilai pasar.\n\n≥ 50 Triliun → 4/8  Large cap (blue chip)\n10–50 T      → 3/8  Mid cap\n 1–10 T      → 2/8  Small cap\n  < 1 T      → 1/8  Micro cap\nN/A          → 0/8  tidak ada data\n\n(Catatan: max 4 poin aktif dari size.\n4 poin dari likuiditas belum diaktifkan)",

  per:
    "PER — maks 8 poin\nPrice-to-Earnings = berapa tahun balik modal dari laba.\n\nPER ≤ 10    → 8/8  Sangat murah\nPER 10–15   → 5/8  Murah\nPER 15–25   → 3/8  Wajar\nPER > 25    → 0/8  Mahal\nPER negatif → 0/8  perusahaan merugi\nN/A         → 0/8  tidak ada data\n\nContoh: PER 6.9 → 8/8 (sangat murah)\nContoh: PER 22  → 3/8 (wajar)",

  pbv:
    "PBV — maks 8 poin\nPrice-to-Book Value = harga ÷ nilai buku per lembar.\n\nPBV < 1.0   → 8/8  Undervalued (harga di bawah aset)\nPBV 1.0–1.5 → 5/8  Fair value\nPBV 1.5–3.0 → 3/8  Moderate\nPBV > 3.0   → 0/8  Premium (mahal)\nN/A         → 0/8  tidak ada data saat sinyal dibuat\n\nContoh: PBV 1.29 → 5/8 (Fair value)\nContoh: PBV 2.59 → 3/8 (Moderate)\nContoh: PBV 5.0  → 0/8 (Premium)",

  "combo bonus":
    "Combo Bonus — maks 15 poin\nBonus untuk kombinasi pola terbaik (backtest).\n\n15 → Consolidation Breakout:\n     50d BO + konsolidasi ketat + move kuat\n     Pola terbaik! D+5 WR = 57.6%\n10 → Quality Breakout:\n     50d BO + move kuat + volatilitas rendah\n 5 → Basic Combo: 50d BO + salah satu kriteria\n 0 → Tidak ada kombo terpenuhi",

  trend:
    "Trend — maks 10 poin\nApakah semua Moving Average sejajar ke atas?\n\n+4 → Harga > EMA20 (short-term uptrend)\n+3 → Harga > EMA200 (long-term uptrend)\n+2 → MACD positif atau expanding\n+1 → Harga > EMA50\n\nContoh 7/10 = EMA20✓ + EMA200✓ + MACD✓\nContoh 4/10 = EMA20✓ + EMA50✓ saja",

  "price action":
    "Price Action — maks 15 poin\nKualitas pergerakan harga hari sinyal.\n\n+5 → Naik ≥ 5% (strong move)\n+3 → Close dekat high (candle solid ≥ 80%)\n+3 → Hari sebelumnya juga naik\n+2 → Momentum 5 hari positif\n+2 → Volume konfirmasi\n\nContoh 10/15 = naik kuat + close solid + prev naik\n0/15 = naik lemah, candle jelek, sebelumnya turun\n\n⚠ Beli di close lebih baik dari besok pagi\n  (gap pagi rata-rata makan +3% return)",

  volume:
    "Volume — maks 10 poin\nVolume hari ini vs rata-rata 20 hari (vol_ratio).\nHanya dihitung jika harga naik hari ini.\n\nvol 2–3×    → 7  Strong (paling bagus)\nvol 1.5–2×  → 6  Above average\nvol 1–1.5×  → 5  Normal, clean breakout\nvol 3–5×    → 5  High (waspada)\nvol 5–10×   → 2  Excessive (berisiko)\nvol ≥ 10×   → 0  Extreme (pump & dump risk)\n\n+2 OBV trending up (smart money masuk)\n\nContoh: 2.4× + OBV naik → 7+2 = 9/10\nContoh: 8.0× → 2/10 (terlalu ramai)",

  "volatility quality":
    "Volatility Quality — maks 10 poin\nATR = rata-rata naik-turun harian (% dari harga).\nBacktest: ATR 3–4% adalah sweet spot terbaik.\n\nATR 3–4% → 10/10  OPTIMAL (D+5 WR 58.2%)\nATR 2–3% →  7/10  Low, bagus\nATR 4–5% →  7/10  Good, masih bagus\nATR 5–6% →  4/10  Moderate\nATR 6–8% →  2/10  High, volatile\nATR < 2% →  0/10  Terlalu datar\nATR > 8% →  0/10  Terlalu liar\n\nContoh: ATR 3.6% → 10/10 (optimal)\nContoh: ATR 7%   →  2/10 (volatile)\nContoh: ATR 9%   →  0/10 (extreme)",
};

function strategyTip(name: string): string {
  const key = name.toLowerCase().replace(/_/g, " ");
  return STRATEGY_TIPS[key] ?? "";
}

// ── Market condition banner ────────────────────────────────────────────────
function MarketConditionBanner({ mc }: { mc: MarketCondition }) {
  const colorMap: Record<string, string> = {
    green: "bg-green-500/10 border-green-500/30 text-green-300",
    yellow: "bg-yellow-500/10 border-yellow-500/30 text-yellow-300",
    orange: "bg-orange-500/10 border-orange-500/30 text-orange-300",
    red: "bg-red-500/10 border-red-500/30 text-red-300",
    gray: "bg-gray-500/10 border-gray-500/30 text-gray-300",
  };
  const cls = colorMap[mc.color] ?? colorMap.gray;

  const Icon = mc.condition_id === "bull"
    ? TrendingUp
    : mc.condition_id === "bear"
    ? TrendingDown
    : Minus;

  const fmt = (v: number | null | undefined, suffix = "%") =>
    v == null ? "N/A" : `${v >= 0 ? "+" : ""}${v.toFixed(1)}${suffix}`;

  return (
    <div className={cn("rounded-xl border px-4 py-3 text-xs", cls)}>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5">
        <span className="font-semibold text-sm flex items-center gap-1.5">
          <Icon size={14} />
          Kondisi Market: {mc.label}
        </span>
        {mc.ihsg && (
          <span>IHSG {mc.ihsg.toLocaleString()}</span>
        )}
        {mc.chg_5d != null && <span>5 hari: <strong>{fmt(mc.chg_5d)}</strong></span>}
        {mc.chg_20d != null && <span>20 hari: <strong>{fmt(mc.chg_20d)}</strong></span>}
        {mc.drawdown_from_peak != null && mc.drawdown_from_peak < -3 && (
          <span>Dari puncak: <strong>{fmt(mc.drawdown_from_peak)}</strong></span>
        )}
      </div>
      <p className="mt-1.5 opacity-80 leading-relaxed">{mc.advice}</p>
    </div>
  );
}


// ── AI News ────────────────────────────────────────────────────────────────
function AiNewsSection({
  ticker,
  stockName,
  signalDate,
  preloadedSummary,
  preloadedSentiment,
}: {
  ticker: string;
  stockName: string;
  signalDate: string;
  preloadedSummary?: string | null;
  preloadedSentiment?: string | null;
}) {
  const [news, setNews] = useState<AiNews | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [fetched, setFetched] = useState(false);

  // If preloaded news exists from batch job, display it directly
  if (preloadedSummary) {
    const sentiment = preloadedSentiment ?? "";
    const sentimentColor = sentiment === "Positif"
      ? "text-green-400"
      : sentiment === "Negatif"
      ? "text-red-400"
      : "text-yellow-400";

    return (
      <div className="mt-3 border border-blue-500/20 rounded-lg bg-blue-500/5 p-3 space-y-2">
        <div className="flex items-center gap-2">
          <Newspaper size={13} className="text-blue-400" />
          <span className="text-xs font-medium text-blue-400">Berita AI ({signalDate})</span>
          {sentiment && (
            <span className={`text-[10px] font-medium ml-1 ${sentimentColor}`}>{sentiment}</span>
          )}
          <span className="text-[10px] text-[var(--muted-foreground)] ml-auto">pre-generated</span>
        </div>
        <p className="text-xs text-[var(--foreground)] whitespace-pre-line leading-relaxed">{preloadedSummary}</p>
      </div>
    );
  }

  const fetchNews = async () => {
    if (loading) return;
    setLoading(true);
    setError("");
    try {
      const data = await api.getAiNews(ticker, { company_name: stockName, signal_date: signalDate });
      setNews(data);
      setFetched(true);
    } catch (e: any) {
      setError(e.message ?? "Gagal memuat berita");
    } finally {
      setLoading(false);
    }
  };

  if (!fetched) {
    return (
      <button
        onClick={fetchNews}
        disabled={loading}
        className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-600/15 text-blue-400 border border-blue-600/25 text-xs hover:bg-blue-600/25 disabled:opacity-50"
      >
        {loading ? <Loader2 size={13} className="animate-spin" /> : <Newspaper size={13} />}
        {loading ? "Mencari berita..." : "Muat Berita AI"}
      </button>
    );
  }

  if (error) return <p className="text-xs text-red-400">{error}</p>;
  if (!news) return null;

  return (
    <div className="mt-3 border border-blue-500/20 rounded-lg bg-blue-500/5 p-3 space-y-2">
      <div className="flex items-center gap-2">
        <Newspaper size={13} className="text-blue-400" />
        <span className="text-xs font-medium text-blue-400">Berita AI ({signalDate})</span>
        <span className="text-[10px] text-[var(--muted-foreground)] ml-auto">{news.model}</span>
      </div>
      <p className="text-xs text-[var(--foreground)] whitespace-pre-line leading-relaxed">{news.summary}</p>
      {news.sources.length > 0 && (
        <div className="space-y-1">
          <p className="text-[10px] text-[var(--muted-foreground)]">Sumber:</p>
          {news.sources.map((src, i) => (
            <a key={i} href={src.url} target="_blank" rel="noopener noreferrer"
              className="flex items-center gap-1 text-[10px] text-blue-400 hover:underline truncate">
              <ExternalLink size={9} /> {src.title || src.url}
            </a>
          ))}
        </div>
      )}
    </div>
  );
}

// ── Signal detail ──────────────────────────────────────────────────────────
function SignalDetail({ signal, mc }: { signal: Signal; mc: MarketCondition | null }) {
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
      {/* Strategy Breakdown */}
      <div>
        <h3 className="font-semibold mb-0.5 text-sm">Strategy Breakdown</h3>
        <p className="text-[10px] text-[var(--muted-foreground)] mb-2">
          X/Y = poin didapat / maks · hover nama untuk detail tier poin
        </p>
        <div className="space-y-2">
          {signal.strategy_details.map((d, i) => {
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
                      <div
                        className={pct === 0 ? "bg-[var(--border)] h-1.5 rounded-full" : "bg-[var(--accent-foreground)] h-1.5 rounded-full"}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                    <span className={cn("w-10 text-right font-mono", isZero ? "text-[var(--muted-foreground)]" : "")}>
                      {d.score}/{d.max_score}
                    </span>
                  </div>
                </div>
                {d.description && (
                  <p className={cn("text-[10px] mt-0.5 pl-1", isUnavailable ? "text-orange-400/70" : "text-[var(--muted-foreground)]")}>
                    {d.description}
                  </p>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Tracking */}
      <div>
        <h3 className="font-semibold mb-2 text-sm">Signal Tracking</h3>
        {signal.tracking.length === 0 ? (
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
              {signal.tracking.map((t, idx) => {
                const prevT = idx > 0 ? signal.tracking[idx - 1] : null;
                const prevPrevT = idx > 1 ? signal.tracking[idx - 2] : null;
                const rec = getSmartRec(t, signal, mc, prevT, prevPrevT);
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
          <p>Entry <span className="font-medium text-[var(--foreground)]">{formatNumber(signal.entry_price)}</span> | SL <span className="text-red-400">{formatNumber(signal.stop_loss)}</span> | TP1 <span className="text-green-400">{formatNumber(signal.target_1)}</span>{signal.target_2 ? <> | TP2 <span className="text-green-400">{formatNumber(signal.target_2)}</span></> : null} | R:R {signal.risk_reward_ratio?.toFixed(2) ?? "N/A"}</p>
          <p>Status: <span className="capitalize font-medium text-[var(--foreground)]">{signal.tracking_status}</span>{signal.final_result ? ` — ${signal.final_result}` : ""}</p>
        </div>

        {/* AI News — auto-display if pre-generated by nightly batch job, else show load button */}
        <AiNewsSection
          ticker={signal.ticker}
          stockName={signal.stock_name}
          signalDate={signal.signal_date}
          preloadedSummary={signal.news_summary}
          preloadedSentiment={signal.news_sentiment}
        />
      </div>
    </div>
  );
}
