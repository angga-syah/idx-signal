"use client";

import { useEffect, useRef, useState, useCallback, Fragment } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api, Stock, OHLCVData, IntradayOHLCV, Fundamental, AccumulationSignal, CorporateActions, ForeignFlowEntry, BrokerFlowSummary, BrokerRow } from "@/lib/api";
import { formatNumber, formatPercent, formatMarketCap, cn, exportToCSV } from "@/lib/utils";
import { Download, History, ArrowLeft, ChevronDown, ChevronUp, ChevronLeft, ChevronRight } from "lucide-react";
import { Tooltip } from "@/components/ui/tooltip";
import {
  createChart,
  ColorType,
  CrosshairMode,
  LineStyle,
  type IChartApi,
  type ISeriesApi,
  type Time,
} from "lightweight-charts";

const PERIODS = ["1m", "3m", "6m", "1y", "2y", "5y", "max"];
const MA_OPTIONS = [3, 5, 10, 20, 50, 100, 200, 400];
                   //  3          5          10         20         50         100        200        400
const MA_COLORS = ["#f59e0b", "#38bdf8", "#a78bfa", "#facc15", "#f472b6", "#22d3ee", "#fb923c", "#e879f9"];

export default function ChartPage() {
  const { ticker } = useParams<{ ticker: string }>();
  const chartRef = useRef<HTMLDivElement>(null);
  const chartApiRef = useRef<IChartApi | null>(null);
  const candleSeriesRef = useRef<any>(null);
  const volumeSeriesRef = useRef<any>(null);
  const maSeriesRefs = useRef<Map<number, any>>(new Map());
  const indicatorSeriesRefs = useRef<Map<string, any>>(new Map());

  // Refs untuk menangani logika Zoom
  const savedRangeRef = useRef<any>(null);
  const shouldResetZoomRef = useRef<boolean>(false);

  const [stock, setStock] = useState<Stock | null>(null);
  const [ohlcv, setOhlcv] = useState<OHLCVData[]>([]);
  const [period, setPeriod] = useState("1y");
  const [enabledMAs, setEnabledMAs] = useState<Set<number>>(new Set([20, 50]));
  const [showRSI, setShowRSI] = useState(false); // RSI logic placeholder
  const [showMACD, setShowMACD] = useState(false); // MACD logic placeholder
  const [showBB, setShowBB] = useState(false);
  const [showSignals, setShowSignals] = useState(true);
  const [showAccum, setShowAccum] = useState(true);
  const [showSR, setShowSR] = useState(false);
  const [chartType, setChartType] = useState<"candle" | "line">("candle");
  const [loading, setLoading] = useState(true);
  const [indicators, setIndicators] = useState<Record<string, Array<{ time: string; value: number }>>>({});
  const [fundamentals, setFundamentals] = useState<Fundamental | null>(null);
  const [crosshairBar, setCrosshairBar] = useState<OHLCVData | null>(null);
  const [accumHistory, setAccumHistory] = useState<AccumulationSignal[]>([]);
  const [corpActions, setCorpActions] = useState<CorporateActions | null>(null);
  const [foreignFlow, setForeignFlow] = useState<ForeignFlowEntry[]>([]);
  const [chartInterval, setChartInterval] = useState<"daily" | "5m">("daily");
  const [intradayData, setIntradayData] = useState<IntradayOHLCV[]>([]);
  const [intradayDays, setIntradayDays] = useState(5);
  const [intradayLoading, setIntradayLoading] = useState(false);
  const [crosshairIntraday, setCrosshairIntraday] = useState<IntradayOHLCV | null>(null);

  // 1. FETCH HARGA UTAMA (Blocking - Shows Loading)
  // Hanya berjalan jika Ticker atau Period berubah
  useEffect(() => {
    if (!ticker) return;
    
    let active = true;
    setLoading(true); // Tampilkan loading hanya untuk perubahan data utama

    const loadPrices = async () => {
      try {
        const [stockData, priceData] = await Promise.all([
          api.getStock(ticker as string),
          api.getChartOHLCV(ticker as string, { period }),
        ]);

        if (active) {
          setStock(stockData);
          setOhlcv(priceData);

          // Fetch fundamentals & accumulation history sekalian
          api.getStockFundamentals(ticker as string).then((funds) => {
             if (active && funds.length) setFundamentals(funds[0]);
          }).catch(() => {
             if (active) setFundamentals(null);
          });
          api.getAccumulationHistory(ticker as string).then((hist) => {
             if (active) setAccumHistory(hist);
          }).catch(() => {});
          api.getCorporateActions(ticker as string).then((ca) => {
             if (active) setCorpActions(ca);
          }).catch(() => {});
          api.getForeignFlow(ticker as string, { limit: 60 }).then((ff) => {
             if (active) setForeignFlow(ff);
          }).catch(() => {});
        }
      } catch (e) {
        console.error(e);
      } finally {
        if (active) setLoading(false);
      }
    };

    loadPrices();
    return () => { active = false; };
  }, [ticker, period]);

  // 2. FETCH INDIKATOR (Non-Blocking / Background)
  // Berjalan saat Ticker, Period, ATAU enabledMAs berubah
  // TIDAK memicu setLoading(true), jadi chart tidak hilang/flicker
  useEffect(() => {
    if (!ticker) return;

    let active = true;
    
    const loadIndicators = async () => {
      try {
        const inds = await api.getChartIndicators(ticker as string, {
          period,
          indicators: [
            ...Array.from(enabledMAs).map((p) => `ema_${p}`),
            "rsi_14", "macd", "macd_signal", "macd_histogram",
            "bb_upper", "bb_middle", "bb_lower",
          ].join(","),
        });
        
        if (active) {
          setIndicators(inds);
        }
      } catch (e) {
        console.error(e);
      }
    };

    loadIndicators();
    return () => { active = false; };
  }, [ticker, period, enabledMAs]);

  // 3. FETCH INTRADAY DATA (when 5m interval selected)
  useEffect(() => {
    if (!ticker || chartInterval !== "5m") return;
    let active = true;
    setIntradayLoading(true);
    setIntradayData([]);
    api.getIntradayOHLCV(ticker as string, intradayDays)
      .then((data) => { if (active) setIntradayData(data); })
      .catch(() => {})
      .finally(() => { if (active) setIntradayLoading(false); });
    return () => { active = false; };
  }, [ticker, chartInterval, intradayDays]);

  // Chart Rendering
  useEffect(() => {
    const isIntraday = chartInterval === "5m";
    const activeData = isIntraday ? intradayData : ohlcv;
    if (!chartRef.current || !activeData.length) return;

    // Reset crosshair saat data berubah (misal ganti period)
    setCrosshairBar(null);
    setCrosshairIntraday(null);

    // --- LOGIKA SMART ZOOM ---
    if (chartApiRef.current) {
      // Jika BUKAN ganti periode (misal: toggle MA, ganti Line/Candle), simpan zoom
      if (!shouldResetZoomRef.current) {
        try {
          const range = chartApiRef.current.timeScale().getVisibleRange();
          if (range) savedRangeRef.current = range;
        } catch { /* ignore */ }
      } else {
        // Jika ganti periode, reset zoom agar fit content data baru
        savedRangeRef.current = null;
      }

      chartApiRef.current.remove();
      chartApiRef.current = null;
      maSeriesRefs.current.clear();
      indicatorSeriesRefs.current.clear();
    }
    // -------------------------

    const chart = createChart(chartRef.current, {
      layout: {
        background: { type: ColorType.Solid, color: "#141414" },
        textColor: "#a3a3a3",
      },
      grid: {
        vertLines: { color: "#1e1e1e" },
        horzLines: { color: "#1e1e1e" },
      },
      crosshair: { mode: CrosshairMode.Normal },
      rightPriceScale: { borderColor: "#262626" },
      timeScale: {
        borderColor: "#262626",
        timeVisible: true,
        secondsVisible: isIntraday,
        // Skip weekend gaps (no trading data on Sat/Sun)
        // Daily data: time is string "YYYY-MM-DD"; intraday: Unix seconds number
        tickMarkFormatter: (time: number | string) => {
          let d: Date;
          if (typeof time === "string") {
            // daily: "2026-02-28" — parse directly (no *1000)
            d = new Date(time + "T00:00:00Z");
          } else {
            d = new Date(time * 1000);
          }
          const day = d.getUTCDay();
          if (day === 0 || day === 6) return "";  // hide Sat/Sun labels
          const mm = String(d.getUTCMonth() + 1).padStart(2, "0");
          const dd = String(d.getUTCDate()).padStart(2, "0");
          return `${mm}/${dd}`;
        },
      },
      width: chartRef.current.clientWidth,
      height: window.innerWidth < 768 ? 300 : 500,
    });
    chartApiRef.current = chart;

    // Main price series
    let mainSeries: any;
    if (!isIntraday && chartType === "line") {
      mainSeries = chart.addLineSeries({
        color: "#3b82f6",
        lineWidth: 2,
        crosshairMarkerVisible: true,
        crosshairMarkerRadius: 4,
      });
      mainSeries.setData(
        ohlcv.map((d) => ({ time: d.time as Time, value: d.close }))
      );
    } else {
      mainSeries = chart.addCandlestickSeries({
        upColor: "#22c55e",
        downColor: "#ef4444",
        borderDownColor: "#ef4444",
        borderUpColor: "#22c55e",
        wickDownColor: "#ef4444",
        wickUpColor: "#22c55e",
      });
      if (isIntraday) {
        mainSeries.setData(
          intradayData.map((d) => ({
            time: d.time as Time,
            open: d.open,
            high: d.high,
            low: d.low,
            close: d.close,
          }))
        );
      } else {
        mainSeries.setData(
          ohlcv.map((d) => ({
            time: d.time as Time,
            open: d.open,
            high: d.high,
            low: d.low,
            close: d.close,
          }))
        );
      }
    }
    candleSeriesRef.current = mainSeries;

    // Volume
    const volumeSeries = chart.addHistogramSeries({
      priceFormat: { type: "volume" },
      priceScaleId: "volume",
    });
    chart.priceScale("volume").applyOptions({
      scaleMargins: { top: 0.85, bottom: 0 },
    });

    const volData = activeData.map((d) => ({
      time: d.time as Time,
      value: d.volume,
      color: d.close >= d.open ? "rgba(34,197,94,0.3)" : "rgba(239,68,68,0.3)",
    }));
    volumeSeries.setData(volData);
    volumeSeriesRef.current = volumeSeries;

    // Crosshair → update OHLCV panel
    chart.subscribeCrosshairMove((param) => {
      if (param.time) {
        if (isIntraday) {
          const bar = intradayData.find((b) => b.time === (param.time as unknown as number));
          if (bar) setCrosshairIntraday(bar);
        } else {
          const bar = ohlcv.find((b) => b.time === param.time);
          if (bar) setCrosshairBar(bar);
        }
      } else {
        setCrosshairBar(null);
        setCrosshairIntraday(null);
      }
    });

    // Support & Resistance price lines (both daily and intraday)
    if (showSR) {
      const srData = isIntraday ? intradayData : ohlcv;
      const lookback = isIntraday ? 20 : 10;
      const currentPrice = srData[srData.length - 1].close;

      const resistance = clusterSRLevels(detectSwingHighs(srData, lookback))
        .filter((l) => l > currentPrice)
        .sort((a, b) => a - b)
        .slice(0, 3);
      const support = clusterSRLevels(detectSwingLows(srData, lookback))
        .filter((l) => l < currentPrice)
        .sort((a, b) => b - a)
        .slice(0, 3);

      resistance.forEach((level) => {
        mainSeries.createPriceLine({ price: level, color: "#f97316", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "R" });
      });
      support.forEach((level) => {
        mainSeries.createPriceLine({ price: level, color: "#06b6d4", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "S" });
      });
    }

    // MAs, BB, Signals — only in daily mode
    if (isIntraday) {
      chart.timeScale().fitContent();
      shouldResetZoomRef.current = false;
      const handleResize = () => {
        if (chartRef.current && chartApiRef.current) {
          chartApiRef.current.applyOptions({ width: chartRef.current.clientWidth });
        }
      };
      window.addEventListener("resize", handleResize);
      return () => { window.removeEventListener("resize", handleResize); };
    }

    // MAs
    enabledMAs.forEach((maPeriod, idx) => {
      const key = `ema_${maPeriod}`;
      const maData = indicators[key];
      // Jika data belum ada (sedang loading background), skip saja dulu
      if (!maData?.length) return;

      const maSeries = chart.addLineSeries({
        color: MA_COLORS[MA_OPTIONS.indexOf(maPeriod) % MA_COLORS.length],
        lineWidth: 1,
        title: `EMA ${maPeriod}`,
      });
      maSeries.setData(maData.map((d) => ({ time: d.time as Time, value: d.value })));
      maSeriesRefs.current.set(maPeriod, maSeries);
    });

    // Bollinger Bands
    if (showBB) {
      ["bb_upper", "bb_middle", "bb_lower"].forEach((key, i) => {
        const data = indicators[key];
        if (!data?.length) return;
        const color = i === 1 ? "#6366f1" : "#6366f180";
        const series = chart.addLineSeries({
          color,
          lineWidth: 1,
          lineStyle: i === 1 ? 0 : 2,
          title: key.replace("bb_", "BB "),
        });
        series.setData(data.map((d) => ({ time: d.time as Time, value: d.value })));
        indicatorSeriesRefs.current.set(key, series);
      });
    }

    // Signals + Accumulation markers (combined + sorted)
    if (chartType === "candle") {
      const start = ohlcv[0]?.time;
      const end = ohlcv[ohlcv.length - 1]?.time;
      const promises: Promise<any>[] = [];
      if (showSignals) {
        promises.push(api.getChartSignals(ticker as string, { start_date: start, end_date: end }));
      } else {
        promises.push(Promise.resolve([]));
      }
      if (showAccum) {
        promises.push(api.getAccumulationMarkers(ticker as string, { start_date: start, end_date: end }));
      } else {
        promises.push(Promise.resolve([]));
      }
      // Also add corporate action markers (dividends + splits)
      promises.push(api.getCorporateActions(ticker as string).catch(() => null));

      Promise.all(promises).then(([sigs, accumMarkers, caData]) => {
        const buyMarkers = (sigs as any[]).map((s: any) => ({
          time: s.time as Time,
          position: "belowBar" as const,
          color: s.color,
          shape: "arrowUp" as const,
          text: s.text,
        }));
        const accMarkers = (accumMarkers as any[]).map((s: any) => ({
          time: s.time as Time,
          position: "aboveBar" as const,
          color: s.color,
          shape: "circle" as const,
          text: s.text,
        }));
        // Corporate action markers (prefer IDX events, fallback to yfinance)
        const caMarkers: any[] = [];
        if (caData) {
          const idxEvents = caData.idx_events ?? [];
          if (idxEvents.length > 0) {
            // Use IDX CA events — show key types as markers
            const markerColorMap: Record<string, string> = {
              teal: "#14b8a6", orange: "#f97316", blue: "#3b82f6",
              cyan: "#06b6d4", purple: "#a855f7", green: "#22c55e",
              yellow: "#eab308", pink: "#ec4899", red: "#ef4444",
              indigo: "#6366f1", violet: "#8b5cf6", gray: "#9ca3af", emerald: "#10b981",
            };
            const shortLabel: Record<string, string> = {
              "Dividen Saham": "DIV", "Stock Split": "SPLIT", "Rights Issue": "HMETD",
              "Rights Issue (Tanpa HMETD)": "Rights", "Buyback": "BUY", "Merger": "M&A",
              "ESOP/MSOP": "ESOP", "Saham Bonus": "BONUS", "Waran": "WRN",
            };
            idxEvents.forEach((ev: any) => {
              if (!ev.date || ev.date < (start || "") || ev.date > (end || "9999")) return;
              const label = shortLabel[ev.type] ?? ev.type.slice(0, 4).toUpperCase();
              caMarkers.push({
                time: ev.date as Time,
                position: "aboveBar" as const,
                color: markerColorMap[ev.color] ?? "#9ca3af",
                shape: "circle" as const,
                text: label,
              });
            });
          } else {
            // Fallback: yfinance dividends & splits
            (caData.dividends || []).forEach((d: any) => {
              if (d.date >= (start || "") && d.date <= (end || "9999")) {
                caMarkers.push({
                  time: d.date as Time,
                  position: "aboveBar" as const,
                  color: "#eab308",
                  shape: "circle" as const,
                  text: `D ${d.amount?.toFixed(0)}`,
                });
              }
            });
            (caData.splits || []).forEach((s: any) => {
              if (s.date >= (start || "") && s.date <= (end || "9999")) {
                caMarkers.push({
                  time: s.date as Time,
                  position: "aboveBar" as const,
                  color: "#f97316",
                  shape: "circle" as const,
                  text: `Split ${s.label}`,
                });
              }
            });
          }
        }
        const allMarkers = [...buyMarkers, ...accMarkers, ...caMarkers].sort((a, b) =>
          String(a.time) < String(b.time) ? -1 : String(a.time) > String(b.time) ? 1 : 0
        );
        if (candleSeriesRef.current?.setMarkers) {
          candleSeriesRef.current.setMarkers(allMarkers);
        }
      }).catch(() => {});
    }

    // --- RESTORE ZOOM ---
    if (savedRangeRef.current) {
      try {
        chart.timeScale().setVisibleRange(savedRangeRef.current);
      } catch {
        chart.timeScale().fitContent();
      }
    } else {
      chart.timeScale().fitContent();
    }
    
    // Reset flag setelah render selesai
    shouldResetZoomRef.current = false;

    const handleResize = () => {
      if (chartRef.current && chartApiRef.current) {
        chartApiRef.current.applyOptions({ width: chartRef.current.clientWidth });
      }
    };
    window.addEventListener("resize", handleResize);

    return () => {
      window.removeEventListener("resize", handleResize);
    };
  }, [ohlcv, intradayData, chartInterval, indicators, enabledMAs, showBB, showSignals, showAccum, showSR, chartType, ticker]);

  const toggleMA = (p: number) => {
    const next = new Set(enabledMAs);
    if (next.has(p)) next.delete(p);
    else next.add(p);
    setEnabledMAs(next);
  };

  const exportPrices = () => {
    if (!ohlcv.length) return;
    exportToCSV(
      ohlcv.map((d) => ({ Date: d.time, Open: d.open, High: d.high, Low: d.low, Close: d.close, Volume: d.volume })),
      `${ticker}_prices.csv`
    );
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2 md:gap-3">
          <button onClick={() => window.history.back()} className="p-1.5 rounded-lg bg-[var(--card)] border border-[var(--border)] hover:bg-[var(--muted)]">
            <ArrowLeft size={16} />
          </button>
          <div>
            <h1 className="text-xl md:text-2xl font-bold">{ticker}</h1>
            {stock && <p className="text-xs md:text-sm text-[var(--muted-foreground)]">{stock.name} - {stock.sector_name}</p>}
          </div>
        </div>
        <div className="flex items-center gap-1.5 md:gap-2">
          <Link href={`/signals/${ticker}`} className="flex items-center gap-1 md:gap-1.5 px-2 md:px-3 py-1 md:py-1.5 rounded-lg bg-blue-600/20 text-blue-400 border border-blue-600/30 text-xs md:text-sm hover:bg-blue-600/30">
            <History size={14} /> <span className="hidden sm:inline">Signal History</span><span className="sm:hidden">Signals</span>
          </Link>
          <button onClick={exportPrices} className="flex items-center gap-1 md:gap-1.5 px-2 md:px-3 py-1 md:py-1.5 rounded-lg bg-green-600/20 text-green-400 border border-green-600/30 text-xs md:text-sm hover:bg-green-600/30">
            <Download size={14} /> Export
          </button>
        </div>
      </div>

      {/* Interval + Period selector */}
      <div className="flex items-center gap-1 md:gap-2 flex-wrap">
        {/* Interval toggle */}
        <button
          onClick={() => setChartInterval("daily")}
          className={cn(
            "px-2 md:px-3 py-0.5 md:py-1 rounded text-[10px] md:text-xs font-medium border",
            chartInterval === "daily"
              ? "bg-blue-600/30 text-blue-300 border-blue-600/40"
              : "bg-[var(--card)] border-[var(--border)] text-[var(--muted-foreground)] hover:bg-[var(--muted)]"
          )}
        >
          Daily
        </button>
        <button
          onClick={() => setChartInterval("5m")}
          className={cn(
            "px-2 md:px-3 py-0.5 md:py-1 rounded text-[10px] md:text-xs font-medium border",
            chartInterval === "5m"
              ? "bg-orange-600/30 text-orange-300 border-orange-600/40"
              : "bg-[var(--card)] border-[var(--border)] text-[var(--muted-foreground)] hover:bg-[var(--muted)]"
          )}
        >
          5 Min
        </button>
        <span className="text-[var(--border)]">|</span>

        {/* Daily period or intraday days selector */}
        {chartInterval === "daily" ? (
          PERIODS.map((p) => (
            <button
              key={p}
              onClick={() => {
                shouldResetZoomRef.current = true;
                setPeriod(p);
              }}
              className={cn(
                "px-2 md:px-3 py-0.5 md:py-1 rounded text-[10px] md:text-xs uppercase font-medium",
                period === p
                  ? "bg-[var(--accent)] text-[var(--accent-foreground)]"
                  : "bg-[var(--card)] border border-[var(--border)] text-[var(--muted-foreground)] hover:bg-[var(--muted)]"
              )}
            >
              {p}
            </button>
          ))
        ) : (
          [1, 3, 5, 10, 30, 60].map((d) => (
            <button
              key={d}
              onClick={() => setIntradayDays(d)}
              className={cn(
                "px-2 md:px-3 py-0.5 md:py-1 rounded text-[10px] md:text-xs font-medium",
                intradayDays === d
                  ? "bg-[var(--accent)] text-[var(--accent-foreground)]"
                  : "bg-[var(--card)] border border-[var(--border)] text-[var(--muted-foreground)] hover:bg-[var(--muted)]"
              )}
            >
              {d}d
            </button>
          ))
        )}
      </div>

      {/* Chart type + MA toggles */}
      <div className="flex items-center gap-1 md:gap-2 flex-wrap">
        <button
          onClick={() => setChartType(chartType === "candle" ? "line" : "candle")}
          className={cn("px-1.5 md:px-2 py-0.5 rounded text-[10px] md:text-xs font-medium border", "border-[var(--border)] text-[var(--muted-foreground)] bg-[var(--card)] hover:bg-[var(--muted)]")}
        >
          {chartType === "candle" ? "Line" : "Candle"}
        </button>
        <span className="mx-0.5 md:mx-1 text-[var(--border)]">|</span>
        <span className="text-[10px] md:text-xs text-[var(--muted-foreground)] mr-0.5">MA:</span>
        {MA_OPTIONS.map((p, i) => (
          <button
            key={p}
            onClick={() => toggleMA(p)}
            className={cn(
              "px-2 py-0.5 rounded text-xs font-medium border",
              enabledMAs.has(p)
                ? "border-transparent text-white"
                : "border-[var(--border)] text-[var(--muted-foreground)] bg-[var(--card)]"
            )}
            style={enabledMAs.has(p) ? { backgroundColor: MA_COLORS[i % MA_COLORS.length] + "55", color: MA_COLORS[i % MA_COLORS.length] } : {}}
          >
            {p}
          </button>
        ))}
        <span className="mx-2 text-[var(--border)]">|</span>
        <button onClick={() => setShowBB(!showBB)} className={cn("px-2 py-0.5 rounded text-xs font-medium border", showBB ? "bg-sky-500/30 text-sky-300 border-sky-400/50" : "border-[var(--border)] text-[var(--muted-foreground)] bg-[var(--card)]")}>
          BB
        </button>
        <button onClick={() => setShowSignals(!showSignals)} className={cn("px-2 py-0.5 rounded text-xs font-medium border", showSignals ? "bg-teal-500/30 text-teal-300 border-teal-400/50" : "border-[var(--border)] text-[var(--muted-foreground)] bg-[var(--card)]")}>
          Signals
        </button>
        <button onClick={() => setShowAccum(!showAccum)} className={cn("px-2 py-0.5 rounded text-xs font-medium border", showAccum ? "bg-violet-500/30 text-violet-300 border-violet-400/50" : "border-[var(--border)] text-[var(--muted-foreground)] bg-[var(--card)]")}>
          Accum
        </button>
        <button onClick={() => setShowSR(!showSR)} className={cn("px-2 py-0.5 rounded text-xs font-medium border", showSR ? "bg-amber-500/30 text-amber-300 border-amber-400/50" : "border-[var(--border)] text-[var(--muted-foreground)] bg-[var(--card)]")}>
          S/R
        </button>
      </div>

      {/* Chart */}
      {(loading || (chartInterval === "5m" && intradayLoading)) ? (
        <div className="h-[500px] bg-[var(--card)] rounded-xl border border-[var(--border)] flex items-center justify-center text-[var(--muted-foreground)]">
          Loading chart...
        </div>
      ) : (chartInterval === "5m" ? intradayData.length === 0 : ohlcv.length === 0) ? (
        <div className="h-[500px] bg-[var(--card)] rounded-xl border border-[var(--border)] flex items-center justify-center text-[var(--muted-foreground)]">
          {chartInterval === "5m"
            ? "No intraday data. Data saved during market hours (09:00-16:15 WIB)."
            : `No price data available for ${ticker}. Run data fetch first.`}
        </div>
      ) : (
        <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-2">
          <div ref={chartRef} />
        </div>
      )}

      {/* Price summary — follows crosshair */}
      {(chartInterval === "5m" ? intradayData.length > 0 : ohlcv.length > 0) && (
        <div className="space-y-1">
          {chartInterval === "5m" ? (
            crosshairIntraday && (
              <p className="text-xs text-[var(--muted-foreground)]">
                {(() => { const d = new Date(crosshairIntraday.time * 1000); return `${d.getUTCFullYear()}/${String(d.getUTCMonth()+1).padStart(2,'0')}/${String(d.getUTCDate()).padStart(2,'0')} ${String(d.getUTCHours()).padStart(2,'0')}:${String(d.getUTCMinutes()).padStart(2,'0')}`; })()} WIB <span className="text-[var(--muted-foreground)]/60">(hover)</span>
              </p>
            )
          ) : (
            crosshairBar && (
              <p className="text-xs text-[var(--muted-foreground)]">
                {crosshairBar.time} <span className="text-[var(--muted-foreground)]/60">(hover)</span>
              </p>
            )
          )}
          {/* Bar OHLCV (hover / latest) */}
          <div className="grid grid-cols-3 md:grid-cols-6 gap-2 md:gap-3">
            {chartInterval === "5m" ? (() => {
              const bar = crosshairIntraday ?? intradayData[intradayData.length - 1];
              const idx = crosshairIntraday ? intradayData.findIndex((b) => b.time === crosshairIntraday.time) : intradayData.length - 1;
              const prev = idx > 0 ? intradayData[idx - 1] : bar;
              const change = ((bar.close - prev.close) / prev.close) * 100;
              const turnover = bar.volume * bar.close;  // volume = shares, no ×100
              return (
                <>
                  <MiniStat label="Open" value={formatNumber(bar.open)} />
                  <MiniStat label="High" value={formatNumber(bar.high)} />
                  <MiniStat label="Low" value={formatNumber(bar.low)} />
                  <MiniStat label="Close" value={formatNumber(bar.close)} />
                  <MiniStat label="Volume" value={(() => { const l = Math.round(bar.volume / 100); return l > 0 ? formatNumber(l) + " lot" : bar.volume > 0 ? bar.volume + " lbr" : "0"; })()} sub={formatMarketCap(turnover)} />
                  <MiniStat label="Change" value={formatPercent(change)} color={change >= 0 ? "text-green-400" : "text-red-400"} />
                </>
              );
            })() : (() => {
              const bar = crosshairBar ?? ohlcv[ohlcv.length - 1];
              const idx = crosshairBar ? ohlcv.findIndex((b) => b.time === crosshairBar.time) : ohlcv.length - 1;
              const prev = idx > 0 ? ohlcv[idx - 1] : bar;
              const change = ((bar.close - prev.close) / prev.close) * 100;
              const turnover = bar.volume * bar.close;  // volume = shares, no ×100
              return (
                <>
                  <MiniStat label="Open" value={formatNumber(bar.open)} />
                  <MiniStat label="High" value={formatNumber(bar.high)} />
                  <MiniStat label="Low" value={formatNumber(bar.low)} />
                  <MiniStat label="Close" value={formatNumber(bar.close)} />
                  <MiniStat label="Volume" value={(() => { const l = Math.round(bar.volume / 100); return l > 0 ? formatNumber(l) + " lot" : bar.volume > 0 ? bar.volume + " lbr" : "0"; })()} sub={formatMarketCap(turnover)} />
                  <MiniStat label="Change" value={formatPercent(change)} color={change >= 0 ? "text-green-400" : "text-red-400"} />
                </>
              );
            })()}
          </div>

          {/* Period summary — only for daily mode */}
          {chartInterval === "daily" && ohlcv.length > 1 && (() => {
            const pOpen = ohlcv[0].open;
            const pClose = ohlcv[ohlcv.length - 1].close;
            const pHigh = ohlcv.reduce((m, b) => Math.max(m, b.high), 0);
            const pLow = ohlcv.reduce((m, b) => Math.min(m, b.low), Infinity);
            const pChange = pOpen > 0 ? ((pClose - pOpen) / pOpen) * 100 : 0;
            const pVol = ohlcv.reduce((s, b) => s + b.volume, 0);
            const pTurnover = ohlcv.reduce((s, b) => s + b.volume * 100 * b.close, 0);
            return (
              <div>
                <p className="text-[10px] text-[var(--muted-foreground)]/60 mb-1.5 uppercase tracking-wide">
                  Ringkasan Periode ({period} · {ohlcv[0].time} → {ohlcv[ohlcv.length - 1].time})
                </p>
                <div className="grid grid-cols-3 md:grid-cols-6 gap-2 md:gap-3">
                  <MiniStat label="Open Periode" value={formatNumber(pOpen)} />
                  <MiniStat label="High Periode" value={formatNumber(pHigh)} />
                  <MiniStat label="Low Periode" value={formatNumber(pLow)} />
                  <MiniStat label="Close Periode" value={formatNumber(pClose)} />
                  <MiniStat label="Vol Periode" value={formatNumber(pVol) + " lot"} sub={formatMarketCap(pTurnover)} />
                  <MiniStat label="Return Periode" value={formatPercent(pChange)} color={pChange >= 0 ? "text-green-400" : "text-red-400"} />
                </div>
              </div>
            );
          })()}
        </div>
      )}

      {/* Stock info */}
      {stock && (
        <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-4 grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
          <div>
            <span className="text-[var(--muted-foreground)] text-xs">Sector</span>
            <p className="font-medium">{stock.sector_name}</p>
          </div>
          <div>
            <span className="text-[var(--muted-foreground)] text-xs">Board</span>
            <p className="font-medium">{stock.board ?? "N/A"}</p>
          </div>
          <div>
            <span className="text-[var(--muted-foreground)] text-xs">Market Cap</span>
            <p className="font-medium">
              {stock.shares_outstanding && ohlcv.length > 0
                ? formatMarketCap(stock.shares_outstanding * ohlcv[ohlcv.length - 1].close)
                : "N/A"}
            </p>
          </div>
          <div>
            <span className="text-[var(--muted-foreground)] text-xs">Last Data</span>
            <p className="font-medium">{stock.last_price_date ?? "No data"}</p>
          </div>
        </div>
      )}

      {/* Fundamentals */}
      {fundamentals && (
        <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-4">
          <h3 className="font-semibold text-sm mb-3">Fundamentals <span className="text-xs text-[var(--muted-foreground)] font-normal">({fundamentals.date})</span></h3>
          <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-5 gap-3 text-sm">
            <FundItem label="PBV" value={fundamentals.pbv} fmt={(v) => v.toFixed(2)} color={fundamentals.pbv != null ? (fundamentals.pbv < 1 ? "text-green-400" : fundamentals.pbv > 3 ? "text-red-400" : undefined) : undefined} tooltip={"PBV — harga saham dibagi kekayaan bersih per saham.\nContoh: kekayaan Rp1.000/saham, harga Rp700 → PBV 0.7\n\n< 0.5 → sangat murah (tapi cek ada masalah?)\n0.5 – 1 → murah, harga di bawah nilai aset\n1 – 3 → harga wajar\n3 – 5 → mahal, butuh pertumbuhan tinggi\n> 5 → sangat mahal\n\n🟢 Hijau = < 1  |  🔴 Merah = > 3"} />
            <FundItem label="PER" value={fundamentals.per} fmt={(v) => v.toFixed(1)} color={fundamentals.per != null ? (fundamentals.per > 0 && fundamentals.per < 15 ? "text-green-400" : fundamentals.per > 30 ? "text-red-400" : undefined) : undefined} tooltip={"PER — berapa tahun balik modal dari laba perusahaan.\nContoh: harga Rp1.000, laba Rp100/saham → PER 10\n\n< 10 → sangat murah\n10 – 15 → murah\n15 – 25 → wajar\n25 – 40 → mahal\n> 40 → sangat mahal\nN/A → perusahaan merugi (laba negatif)\n\n🟢 Hijau = < 15  |  🔴 Merah = > 30"} />
            <FundItem label="Forward PE" value={fundamentals.forward_pe} fmt={(v) => v.toFixed(1)} tooltip={"Forward PE — PER tapi pakai prediksi laba tahun depan.\n\nForward PE < PER\n→ laba diprediksi naik tahun depan (bagus)\n\nForward PE > PER\n→ laba diprediksi turun tahun depan (waspada)\n\nN/A → tidak ada analis yang meliput saham ini\n(umum untuk saham kecil di IDX)"} />
            <FundItem label="EPS" value={fundamentals.eps} fmt={(v) => formatNumber(v)} tooltip={"EPS — laba bersih perusahaan per lembar saham (Rp).\n\nPositif & naik → perusahaan untung dan tumbuh ✓\nPositif tapi turun → profitabilitas melemah ⚠\nNegatif → perusahaan merugi, PER tidak bisa dihitung\n\nDigunakan untuk menghitung PER dan target harga wajar."} />
            <FundItem label="ROE" value={fundamentals.roe} fmt={(v) => formatPercent(v * 100)} color={fundamentals.roe != null ? (fundamentals.roe > 0.15 ? "text-green-400" : fundamentals.roe < 0 ? "text-red-400" : undefined) : undefined} tooltip={"ROE — dari setiap Rp100 modal pemegang saham,\nberapa yang berhasil jadi laba?\n\nROE 20% = Rp100 modal → Rp20 laba/tahun\n\n< 0% → perusahaan merugi\n0 – 10% → kurang efisien\n10 – 15% → cukup baik\n15 – 25% → bagus (standar investor: >15%)\n> 25% → luar biasa, perusahaan kelas dunia\n\n🟢 Hijau = > 15%  |  🔴 Merah = < 0%"} />
            <FundItem label="ROA" value={fundamentals.roa} fmt={(v) => formatPercent(v * 100)} color={fundamentals.roa != null ? (fundamentals.roa > 0.05 ? "text-green-400" : fundamentals.roa < 0 ? "text-red-400" : undefined) : undefined} tooltip={"ROA — dari setiap Rp100 aset yang dimiliki perusahaan,\nberapa yang berhasil jadi laba operasi?\n\nROA 10% = Rp100 aset → Rp10 laba/tahun\n\n< 0% → operasi bisnis merugi\n0 – 5% → kurang efisien\n5 – 10% → cukup baik\n> 10% → sangat efisien\n\n⚠ Catatan: bisa positif meski ROE negatif\nkarena dihitung dari laba operasi (sebelum\ndikurangi bunga hutang & pajak)\n\n🟢 Hijau = > 5%  |  🔴 Merah = < 0%"} />
            <FundItem label="Dividend Yield" value={fundamentals.dividend_yield} fmt={(v) => formatPercent(v * 100)} color={fundamentals.dividend_yield != null && fundamentals.dividend_yield > 0.03 ? "text-green-400" : undefined} tooltip={"Dividend Yield — berapa dividen yang kamu terima\ndibanding harga beli saham.\n\nYield 5% = beli saham Rp1.000 →\ndapat dividen Rp50/tahun\n\n0% → tidak bayar dividen\n1 – 3% → kecil\n3 – 5% → menarik\n5 – 8% → tinggi (saham sudah besar/matang)\n> 8% → sangat tinggi, cek apakah akan berlanjut\n\n🟢 Hijau = > 3%"} />
            <FundItem label="Debt/Equity" value={fundamentals.debt_to_equity} fmt={(v) => v.toFixed(2)} color={fundamentals.debt_to_equity != null ? (fundamentals.debt_to_equity < 50 ? "text-green-400" : fundamentals.debt_to_equity > 200 ? "text-red-400" : undefined) : undefined} tooltip={"D/E — persentase hutang perusahaan dibanding\nmodal sendiri. (Angka dari data = nilai × 100)\n\nContoh: D/E 50 = hutang = 50% dari modal (aman)\nContoh: D/E 200 = hutang = 2× modal (banyak)\n\n0 – 50 → hampir tanpa hutang, sangat aman\n50 – 100 → hutang normal, masih wajar\n100 – 200 → hutang cukup banyak\n> 200 → hutang besar, perlu perhatian\n\n⚠ Bank & leasing wajar punya D/E sangat tinggi\nkarena bisnis mereka memang pakai uang nasabah\n\n🟢 Hijau = < 50  |  🔴 Merah = > 200"} />
            <FundItem label="Profit Margin" value={fundamentals.profit_margin} fmt={(v) => formatPercent(v * 100)} color={fundamentals.profit_margin != null ? (fundamentals.profit_margin > 0.1 ? "text-green-400" : fundamentals.profit_margin < 0 ? "text-red-400" : undefined) : undefined} tooltip={"Profit Margin — dari setiap Rp100 penjualan,\nberapa yang tersisa jadi laba bersih?\n\nMargin 30% = Rp100 penjualan → Rp30 laba\n\n< 0% → merugi\n0 – 5% → tipis (wajar untuk toko/FMCG)\n5 – 15% → cukup baik\n15 – 30% → bagus\n> 30% → sangat tinggi\n(komoditas boom, tech, farmasi)\n\n🟢 Hijau = > 10%  |  🔴 Merah = < 0%"} />
            <FundItem label="Op. Margin" value={fundamentals.operating_margin} fmt={(v) => formatPercent(v * 100)} tooltip={"Op. Margin — dari setiap Rp100 penjualan,\nberapa laba dari operasi bisnis inti?\n(Dihitung sebelum dikurangi bunga hutang & pajak)\n\nBisa POSITIF meski Profit Margin NEGATIF:\n→ artinya bisnis intinya sehat, tapi beban\nbunga hutang atau pajak yang besar\nmembuat laba bersih jadi negatif.\n\nIdenya: Op. Margin cerminkan efisiensi bisnis,\nProfit Margin cerminkan kondisi keseluruhan."} />
            <FundItem label="Rev. Growth" value={fundamentals.revenue_growth} fmt={(v) => formatPercent(v * 100)} color={fundamentals.revenue_growth != null ? (fundamentals.revenue_growth > 0 ? "text-green-400" : "text-red-400") : undefined} tooltip={"Rev. Growth — pertumbuhan pendapatan\ndibanding tahun lalu.\n\n< 0% → pendapatan turun, bisnis menyusut ⚠\n0 – 10% → tumbuh lambat\n10 – 20% → tumbuh sehat\n> 20% → tumbuh kencang ✓\n\nTips: bacakan bersama Profit Margin.\nPendapatan naik tapi margin turun =\npertumbuhan tidak berkualitas."} />
            <FundItem label="Earn. Growth" value={fundamentals.earnings_growth} fmt={(v) => formatPercent(v * 100)} color={fundamentals.earnings_growth != null ? (fundamentals.earnings_growth > 0 ? "text-green-400" : "text-red-400") : undefined} tooltip={"Earn. Growth — pertumbuhan laba bersih\ndibanding tahun lalu.\n\n< 0% → laba turun ⚠\n0 – 15% → pertumbuhan moderat\n15 – 30% → pertumbuhan bagus\n> 30% → pertumbuhan sangat kuat ✓\n\nN/A → kedua tahun merugi (tidak bisa dihitung)\natau data tidak tersedia di sumber data kami."} />
            <FundItem label="Beta" value={fundamentals.beta} fmt={(v) => v.toFixed(2)} tooltip={"Beta — seberapa besar saham ikut naik/turun\nbersama IHSG (dihitung 12 bulan terakhir).\n\nBeta 1.0 = persis mengikuti IHSG\nBeta 0.5 = IHSG +10% → saham +5%\nBeta 2.0 = IHSG +10% → saham +20%\n\n0 – 0.3 → saham jarang bergerak\n(tidak likuid atau sangat stabil)\n0.3 – 0.7 → lebih tenang dari pasar\n0.7 – 1.3 → mengikuti pasar (normal)\n1.3 – 2.5 → lebih liar dari pasar\n> 2.5 → sangat spekulatif\nNegatif → bergerak berlawanan arah pasar"} />
            <FundItem label="Piotroski" value={fundamentals.piotroski_score} fmt={(v) => String(v)} color={fundamentals.piotroski_score != null ? (fundamentals.piotroski_score >= 7 ? "text-green-400" : fundamentals.piotroski_score <= 3 ? "text-red-400" : undefined) : undefined} tooltip={"Piotroski — 9 ujian kesehatan keuangan perusahaan.\nMasing-masing lulus = +1 poin (total maks 9).\n\nContoh ujian:\n• Apakah laba tahun ini positif?\n• Apakah kas dari operasi positif?\n• Apakah hutang berkurang dari tahun lalu?\n• Apakah tidak cetak saham baru?\n• dll\n\n0 – 2 → kondisi keuangan sangat buruk ⚠\n3 – 4 → kondisi keuangan lemah\n5 – 6 → cukup\n7 – 8 → kondisi keuangan sehat ✓\n9 → lulus semua 9 ujian, sempurna\nN/A → laporan keuangan tidak tersedia"} />
            <FundItem label="Book Value" value={fundamentals.book_value} fmt={(v) => formatNumber(v)} tooltip={"Book Value — kekayaan bersih perusahaan\nper lembar saham (Rp).\n\nCara hitung: total aset dikurangi semua hutang,\nlalu dibagi jumlah saham yang beredar.\n\nDigunakan untuk menghitung PBV:\nPBV = Harga Saham ÷ Book Value\n\n⚠ Perhatian format tampilan:\nAngka pakai locale Indonesia:\nkoma (,) = tanda desimal\ntitik (.) = tanda ribuan\n\nContoh: '137,684' = Rp 137,68 per saham\n(bukan Rp 137 ribu)"} />
          </div>
        </div>
      )}

      {/* Accumulation Signal History */}
      {accumHistory.length > 0 && <AccumulationHistoryPanel signals={accumHistory} />}

      {/* Net Foreign Flow */}
      {foreignFlow.length > 0 && <ForeignFlowPanel data={foreignFlow} />}

      {/* Broker Flow (Stockbit) */}
      <BrokerFlowPanel ticker={ticker as string} />

      {/* Corporate Actions */}
      {corpActions && (
        corpActions.dividends.length > 0 ||
        corpActions.splits.length > 0 ||
        (corpActions.idx_events && corpActions.idx_events.length > 0) ||
        corpActions.calendar.next_earnings
      ) && (
        <CorporateActionsPanel data={corpActions} />
      )}
    </div>
  );
}

// ── Support & Resistance helpers ─────────────────────────────────────────
function detectSwingHighs(data: { high: number }[], lookback: number): number[] {
  const levels: number[] = [];
  for (let i = lookback; i < data.length - lookback; i++) {
    const h = data[i].high;
    let isHigh = true;
    for (let j = i - lookback; j <= i + lookback; j++) {
      if (j !== i && data[j].high >= h) { isHigh = false; break; }
    }
    if (isHigh) levels.push(h);
  }
  return levels;
}

function detectSwingLows(data: { low: number }[], lookback: number): number[] {
  const levels: number[] = [];
  for (let i = lookback; i < data.length - lookback; i++) {
    const l = data[i].low;
    let isLow = true;
    for (let j = i - lookback; j <= i + lookback; j++) {
      if (j !== i && data[j].low <= l) { isLow = false; break; }
    }
    if (isLow) levels.push(l);
  }
  return levels;
}

function clusterSRLevels(levels: number[], threshold = 0.015): number[] {
  if (!levels.length) return [];
  const sorted = [...levels].sort((a, b) => a - b);
  const clusters: number[] = [];
  let i = 0;
  while (i < sorted.length) {
    const group = [sorted[i]];
    while (i + 1 < sorted.length && (sorted[i + 1] - sorted[i]) / sorted[i] < threshold) {
      i++;
      group.push(sorted[i]);
    }
    clusters.push(group.reduce((a, b) => a + b, 0) / group.length);
    i++;
  }
  return clusters;
}
// ─────────────────────────────────────────────────────────────────────────

function MiniStat({ label, value, sub, color }: { label: string; value: string; sub?: string; color?: string }) {
  return (
    <div className="bg-[var(--card)] rounded-lg border border-[var(--border)] p-3">
      <p className="text-xs text-[var(--muted-foreground)]">{label}</p>
      <p className={cn("font-semibold", color)}>{value}</p>
      {sub && <p className="text-[10px] text-[var(--muted-foreground)]/60 mt-0.5">{sub}</p>}
    </div>
  );
}

function FundItem({ label, value, fmt, color, tooltip }: { label: string; value?: number | null; fmt: (v: number) => string; color?: string; tooltip?: string }) {
  return (
    <div>
      {tooltip ? (
        <Tooltip text={tooltip}><span className="text-[var(--muted-foreground)] text-xs">{label}</span></Tooltip>
      ) : (
        <span className="text-[var(--muted-foreground)] text-xs">{label}</span>
      )}
      <p className={cn("font-medium", color)}>{value != null ? fmt(value) : "N/A"}</p>
    </div>
  );
}

function AccumulationHistoryPanel({ signals }: { signals: AccumulationSignal[] }) {
  const [expanded, setExpanded] = useState<number | null>(null);
  const [showAll, setShowAll] = useState(false);
  const visible = showAll ? signals : signals.slice(0, 10);

  const confColor = (c: string) =>
    c === "strong" ? "text-purple-400 bg-purple-500/10 border-purple-500/30"
    : c === "moderate" ? "text-violet-400 bg-violet-500/10 border-violet-500/30"
    : "text-zinc-400 bg-zinc-500/10 border-zinc-500/30";

  return (
    <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-4">
      <div className="flex items-center justify-between mb-3">
        <h3 className="font-semibold text-sm">
          Accumulation Signal History
          <span className="ml-2 text-xs text-[var(--muted-foreground)] font-normal">({signals.length} total)</span>
        </h3>
        <span className="text-xs text-purple-400 bg-purple-500/10 border border-purple-500/30 px-2 py-0.5 rounded">● Purple circles on chart</span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b border-[var(--border)] text-[var(--muted-foreground)]">
              <th className="text-left py-2 pr-3">Date</th>
              <th className="text-right pr-3">Score</th>
              <th className="text-left pr-3">Conf</th>
              <th className="text-right pr-3">Days</th>
              <th className="text-right pr-3">MA Spread</th>
              <th className="text-right pr-3">ATR%</th>
              <th className="text-right pr-3">Entry</th>
              <th className="text-right pr-3">SL</th>
              <th className="text-right">Target</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((s) => (
              <Fragment key={s.id}>
                <tr
                  className="border-b border-[var(--border)]/50 hover:bg-[var(--muted)]/30 cursor-pointer"
                  onClick={() => setExpanded(expanded === s.id ? null : s.id)}
                >
                  <td className="py-2 pr-3 font-medium">{s.signal_date}</td>
                  <td className="text-right pr-3">
                    <span className={cn(
                      "px-1.5 py-0.5 rounded text-[10px] font-bold",
                      s.total_score >= 55 ? "bg-purple-500/20 text-purple-300" :
                      s.total_score >= 45 ? "bg-violet-500/20 text-violet-300" :
                      "bg-zinc-500/20 text-zinc-300"
                    )}>{s.total_score}</span>
                  </td>
                  <td className="pr-3">
                    <span className={cn("px-1.5 py-0.5 rounded border text-[10px] capitalize", confColor(s.confidence))}>
                      {s.confidence}
                    </span>
                  </td>
                  <td className="text-right pr-3">
                    <span className={cn(s.consecutive_days >= 20 ? "text-purple-400 font-bold" : s.consecutive_days >= 10 ? "text-violet-400" : "text-[var(--muted-foreground)]")}>
                      {s.consecutive_days}d
                    </span>
                  </td>
                  <td className="text-right pr-3">
                    <span className={cn(
                      s.ma_spread_pct < 2 ? "text-green-400 font-bold" :
                      s.ma_spread_pct < 3 ? "text-green-400" :
                      s.ma_spread_pct < 5 ? "text-yellow-400" : "text-red-400"
                    )}>
                      {s.ma_spread_pct.toFixed(1)}%
                    </span>
                  </td>
                  <td className="text-right pr-3 text-[var(--muted-foreground)]">{s.atr_pct.toFixed(1)}%</td>
                  <td className="text-right pr-3 text-blue-400">{formatNumber(s.entry_price)}</td>
                  <td className="text-right pr-3 text-red-400">{formatNumber(s.stop_loss)}</td>
                  <td className="text-right text-green-400">{formatNumber(s.target_1)}</td>
                </tr>
                {expanded === s.id && (
                  <tr className="border-b border-[var(--border)]/50">
                    <td colSpan={9} className="py-2 px-2">
                      <div className="bg-purple-500/5 border border-purple-500/20 rounded-lg p-3 grid grid-cols-2 md:grid-cols-4 gap-3 text-[11px]">
                        <div>
                          <span className="text-[var(--muted-foreground)]">vs MA20</span>
                          <p className={cn("font-medium", s.price_to_ma20_pct >= 0 ? "text-green-400" : "text-red-400")}>
                            {s.price_to_ma20_pct >= 0 ? "+" : ""}{s.price_to_ma20_pct.toFixed(1)}%
                          </p>
                        </div>
                        <div>
                          <span className="text-[var(--muted-foreground)]">Volume Ratio</span>
                          <p className="font-medium">{s.volume_ratio.toFixed(2)}x</p>
                        </div>
                        <div>
                          <span className="text-[var(--muted-foreground)]">Indicator Score</span>
                          <p className="font-medium">{s.indicator_score}/10</p>
                        </div>
                        <div>
                          <span className="text-[var(--muted-foreground)]">Flags</span>
                          <div className="flex flex-wrap gap-1 mt-0.5">
                            {s.above_all_ma && <span className="px-1 py-0.5 rounded bg-green-500/10 text-green-400 border border-green-500/30 text-[10px]">ALL MA</span>}
                            {s.is_fresh && <span className="px-1 py-0.5 rounded bg-blue-500/10 text-blue-400 border border-blue-500/30 text-[10px]">FRESH</span>}
                            {s.volume_divergence && <span className="px-1 py-0.5 rounded bg-orange-500/10 text-orange-400 border border-orange-500/30 text-[10px]">VOL DIV</span>}
                            {s.macd_bullish && <span className="px-1 py-0.5 rounded bg-teal-500/10 text-teal-400 border border-teal-500/30 text-[10px]">MACD↑</span>}
                            {s.stoch_bullish && <span className="px-1 py-0.5 rounded bg-cyan-500/10 text-cyan-400 border border-cyan-500/30 text-[10px]">STOCH↑</span>}
                            {s.also_eod && <span className="px-1 py-0.5 rounded bg-yellow-500/10 text-yellow-400 border border-yellow-500/30 text-[10px]">+EOD</span>}
                            {s.also_live && <span className="px-1 py-0.5 rounded bg-pink-500/10 text-pink-400 border border-pink-500/30 text-[10px]">+LIVE</span>}
                          </div>
                        </div>
                      </div>
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>
      {signals.length > 10 && (
        <button
          onClick={() => setShowAll(!showAll)}
          className="mt-3 flex items-center gap-1 text-xs text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
        >
          {showAll ? <><ChevronUp size={12} /> Show less</> : <><ChevronDown size={12} /> Show all {signals.length} signals</>}
        </button>
      )}
    </div>
  );
}

function ForeignFlowPanel({ data }: { data: ForeignFlowEntry[] }) {
  // Convert shares → IDR: net_foreign (shares) × close_price
  const toIdr = (d: ForeignFlowEntry) =>
    d.close_price ? d.net_foreign * d.close_price : null;

  const idrData = data.map((d) => ({ ...d, net_idr: toIdr(d) }));
  const hasIdr = idrData.some((d) => d.net_idr !== null);

  // Use IDR values if available, else fall back to lots
  const getValue = (d: typeof idrData[0]) => d.net_idr ?? d.net_foreign;
  const maxAbs = Math.max(...idrData.map((d) => Math.abs(getValue(d))), 1);

  const last20 = idrData.slice(-20);
  const cumulative20 = last20.reduce((sum, d) => sum + getValue(d), 0);
  const netBuyDays = last20.filter((d) => d.net_foreign > 0).length;

  const fmtIdr = (n: number) => {
    const abs = Math.abs(n);
    if (abs >= 1_000_000_000_000) return `${(n / 1_000_000_000_000).toFixed(2)}T`;
    if (abs >= 1_000_000_000) return `${(n / 1_000_000_000).toFixed(1)}M`;
    if (abs >= 1_000_000) return `${(n / 1_000_000).toFixed(0)}Jt`;
    return String(Math.round(n));
  };
  const fmtVal = (d: typeof idrData[0]) =>
    hasIdr && d.net_idr !== null ? fmtIdr(d.net_idr) : `${d.net_foreign >= 0 ? "+" : ""}${d.net_foreign.toLocaleString()} lot`;

  return (
    <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-4">
      <div className="flex items-center justify-between mb-3">
        <h3 className="font-semibold text-sm">Net Foreign Flow</h3>
        <div className="flex items-center gap-3 text-xs">
          <span className={cn("font-semibold", cumulative20 >= 0 ? "text-green-400" : "text-red-400")}>
            20d: {cumulative20 >= 0 ? "+" : ""}{hasIdr ? fmtIdr(cumulative20) : `${cumulative20.toLocaleString()} lot`}
          </span>
          <span className="text-[var(--muted-foreground)]">
            {netBuyDays}/{last20.length} hari net buy
          </span>
        </div>
      </div>

      {/* Bar chart */}
      <div className="flex items-end gap-0.5 h-20 mb-1">
        {idrData.slice(-40).map((d) => {
          const val = getValue(d);
          const pct = Math.abs(val) / maxAbs;
          const isPositive = d.net_foreign >= 0;
          return (
            <div key={d.date} className="flex-1 flex flex-col items-center justify-end h-full group relative" title={`${d.date}: ${fmtVal(d)}`}>
              <div
                className={cn("w-full rounded-sm transition-opacity", isPositive ? "bg-green-500" : "bg-red-500", "group-hover:opacity-80")}
                style={{ height: `${Math.max(pct * 100, 2)}%` }}
              />
              {/* Tooltip on hover */}
              <div className="absolute bottom-full mb-1 left-1/2 -translate-x-1/2 hidden group-hover:block z-10 pointer-events-none">
                <div className="bg-zinc-900 border border-zinc-700 rounded px-2 py-1 text-[10px] whitespace-nowrap">
                  <p className="text-zinc-400">{d.date}</p>
                  <p className={cn("font-semibold", isPositive ? "text-green-400" : "text-red-400")}>
                    {isPositive ? "+" : ""}{fmtVal(d)}
                  </p>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Date labels - show first, middle, last */}
      {data.length > 0 && (
        <div className="flex justify-between text-[9px] text-[var(--muted-foreground)] mt-1">
          <span>{data[Math.max(0, data.length - 40)]?.date?.slice(5)}</span>
          <span className="text-[10px] text-[var(--muted-foreground)]">
            <span className="inline-block w-2 h-2 bg-green-500 rounded-sm mr-1" />net buy
            <span className="inline-block w-2 h-2 bg-red-500 rounded-sm mx-1 ml-2" />net sell
          </span>
          <span>{data[data.length - 1]?.date?.slice(5)}</span>
        </div>
      )}

      {/* Last 5 days detail */}
      <div className="mt-3 grid grid-cols-5 gap-1 text-[10px]">
        {idrData.slice(-5).map((d) => (
          <div key={d.date} className={cn("rounded p-1.5 text-center border", d.net_foreign >= 0 ? "bg-green-500/10 border-green-500/20" : "bg-red-500/10 border-red-500/20")}>
            <p className="text-[var(--muted-foreground)]">{d.date.slice(5)}</p>
            <p className={cn("font-semibold", d.net_foreign >= 0 ? "text-green-400" : "text-red-400")}>
              {d.net_foreign >= 0 ? "+" : ""}{fmtVal(d)}
            </p>
          </div>
        ))}
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// Broker Flow Panel (Stockbit style)
// ─────────────────────────────────────────────────────────────────────────────

function fmtBrokerVal(v: number): string {
  const abs = Math.abs(v);
  if (abs >= 1e12) return `${(v / 1e12).toFixed(1)}T`;
  if (abs >= 1e9)  return `${(v / 1e9).toFixed(1)}B`;
  if (abs >= 1e6)  return `${(v / 1e6).toFixed(1)}M`;
  if (abs >= 1e3)  return `${(v / 1e3).toFixed(0)}K`;
  return v.toLocaleString("id-ID");
}

function brokerTypeCls(t: string) {
  if (t === "Asing")      return "bg-blue-500/20 text-blue-400 border-blue-500/30";
  if (t === "Pemerintah") return "bg-purple-500/20 text-purple-400 border-purple-500/30";
  return "bg-slate-500/20 text-slate-400 border-slate-500/30";
}

function BrokerFlowPanel({ ticker }: { ticker: string }) {
  type BFMode = "1d" | "7d" | "30d" | "custom";
  const [mode, setMode]               = useState<BFMode>("1d");
  const [dates, setDates]             = useState<string[]>([]);
  const [selectedDate, setSelectedDate] = useState("");
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd]     = useState("");
  const [summary, setSummary]         = useState<BrokerFlowSummary | null>(null);
  const [loading, setLoading]         = useState(false);

  // Load available broker flow dates once
  useEffect(() => {
    api.getBrokerFlowDates().then(d => {
      setDates(d);
      if (d.length > 0) setSelectedDate(d[0]);
    }).catch(() => {});
  }, []);

  // Auto-load when ticker / mode / selectedDate changes (skip custom — needs button)
  useEffect(() => {
    if (!selectedDate || mode === "custom") return;
    let active = true;
    setLoading(true);
    setSummary(null);

    const endDate = selectedDate;
    const startDate = (() => {
      if (mode === "1d") return selectedDate;
      const d = new Date(selectedDate);
      d.setDate(d.getDate() - (mode === "7d" ? 7 : 30));
      return d.toISOString().split("T")[0];
    })();

    api.getBrokerFlowSummary(ticker, { mode: "range", start_date: startDate, end_date: endDate })
      .then(data  => { if (active) setSummary(data); })
      .catch(()   => { if (active) setSummary(null); })
      .finally(() => { if (active) setLoading(false); });

    return () => { active = false; };
  }, [ticker, mode, selectedDate]);

  const loadCustom = async () => {
    if (!customStart || !customEnd) return;
    setLoading(true);
    setSummary(null);
    try {
      const data = await api.getBrokerFlowSummary(ticker, { mode: "range", start_date: customStart, end_date: customEnd });
      setSummary(data);
    } catch { setSummary(null); }
    finally { setLoading(false); }
  };

  // Date navigation
  const dateIdx = dates.indexOf(selectedDate);
  const goPrev  = () => { if (dateIdx < dates.length - 1) setSelectedDate(dates[dateIdx + 1]); };
  const goNext  = () => { if (dateIdx > 0) setSelectedDate(dates[dateIdx - 1]); };

  const buyers  = summary ? [...summary.brokers].filter(b => b.net_value > 0).sort((a, b) => b.net_value - a.net_value).slice(0, 9) : [];
  const sellers = summary ? [...summary.brokers].filter(b => b.net_value < 0).sort((a, b) => a.net_value - b.net_value).slice(0, 9) : [];
  const maxAbs  = summary ? Math.max(...summary.brokers.map(b => Math.abs(b.net_value)), 1) : 1;

  return (
    <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-4">
      {/* Header row */}
      <div className="flex items-center justify-between mb-3 flex-wrap gap-2">
        <h3 className="font-semibold text-sm flex items-center gap-2">
          Broker Flow
          <span className="text-[10px] text-blue-400 font-normal border border-blue-500/30 bg-blue-500/10 px-1.5 py-0.5 rounded">Stockbit</span>
        </h3>

        <div className="flex items-center gap-2 flex-wrap">
          {/* Date navigator (hidden in custom mode) */}
          {mode !== "custom" && (
            <div className="flex items-center gap-1">
              <button onClick={goPrev} disabled={dateIdx >= dates.length - 1 || !selectedDate}
                className="p-1 rounded bg-[var(--background)] border border-[var(--border)] disabled:opacity-30 hover:bg-[var(--muted)]">
                <ChevronLeft size={13} />
              </button>
              <span className="text-xs font-medium min-w-[90px] text-center tabular-nums">
                {selectedDate || "—"}
              </span>
              <button onClick={goNext} disabled={dateIdx <= 0 || !selectedDate}
                className="p-1 rounded bg-[var(--background)] border border-[var(--border)] disabled:opacity-30 hover:bg-[var(--muted)]">
                <ChevronRight size={13} />
              </button>
            </div>
          )}

          {/* Mode toggle */}
          <div className="flex gap-0.5 bg-[var(--background)] border border-[var(--border)] rounded-lg p-0.5">
            {(["1d", "7d", "30d", "custom"] as BFMode[]).map(m => (
              <button key={m} onClick={() => setMode(m)}
                className={cn(
                  "px-2 py-1 rounded text-[11px] font-medium transition-colors",
                  mode === m ? "bg-blue-600 text-white" : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
                )}>
                {m === "1d" ? "1H" : m === "7d" ? "7H" : m === "30d" ? "30H" : "Custom"}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Custom date pickers */}
      {mode === "custom" && (
        <div className="flex items-center gap-2 mb-3 flex-wrap">
          <input type="date" value={customStart} onChange={e => setCustomStart(e.target.value)}
            className="px-2 py-1.5 rounded border border-[var(--border)] bg-[var(--background)] text-sm" />
          <span className="text-[var(--muted-foreground)] text-sm">—</span>
          <input type="date" value={customEnd} onChange={e => setCustomEnd(e.target.value)}
            className="px-2 py-1.5 rounded border border-[var(--border)] bg-[var(--background)] text-sm" />
          <button onClick={loadCustom} disabled={!customStart || !customEnd}
            className="px-3 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded text-sm disabled:opacity-40">
            Tampilkan
          </button>
        </div>
      )}

      {/* Body */}
      {!selectedDate && mode !== "custom" ? (
        <div className="text-center py-6 text-[var(--muted-foreground)] text-sm animate-pulse">Memuat tanggal...</div>
      ) : loading ? (
        <div className="text-center py-6 text-[var(--muted-foreground)] text-sm animate-pulse">Memuat data broker...</div>
      ) : !summary || summary.brokers.length === 0 ? (
        <div className="text-center py-6 text-[var(--muted-foreground)] text-sm">
          Belum ada data broker flow untuk {ticker} pada periode ini.
        </div>
      ) : (
        <div className="space-y-3">
          {/* Date range + net summary */}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-[10px] text-[var(--muted-foreground)]">
              {summary.start_date === summary.end_date
                ? summary.start_date
                : `${summary.start_date} — ${summary.end_date}`}
              <span className="mx-1.5 text-[var(--border)]">·</span>
              {summary.n_net_buyers} buyers / {summary.n_net_sellers} sellers
            </span>
            <div className="flex gap-3 text-xs font-semibold">
              <span className={summary.total_asing_net >= 0 ? "text-green-400" : "text-red-400"}>
                Asing {summary.total_asing_net >= 0 ? "+" : ""}{fmtBrokerVal(summary.total_asing_net)}
              </span>
              <span className={summary.total_lokal_net >= 0 ? "text-green-400" : "text-red-400"}>
                Lokal {summary.total_lokal_net >= 0 ? "+" : ""}{fmtBrokerVal(summary.total_lokal_net)}
              </span>
              {summary.total_pem_net !== 0 && (
                <span className={summary.total_pem_net >= 0 ? "text-green-400" : "text-red-400"}>
                  Pemerintah {summary.total_pem_net >= 0 ? "+" : ""}{fmtBrokerVal(summary.total_pem_net)}
                </span>
              )}
            </div>
          </div>

          {/* Buyers + Sellers side by side */}
          <div className="grid md:grid-cols-2 gap-4">
            <div>
              <p className="text-[10px] font-semibold text-green-400/80 uppercase tracking-wide mb-2">Top Net Buy</p>
              {buyers.length === 0 ? <p className="text-xs text-[var(--muted-foreground)]">—</p> : (
                <div className="space-y-1.5">
                  {buyers.map((b: BrokerRow) => (
                    <div key={b.broker_code} className="flex items-center gap-1.5">
                      <span className="font-mono font-bold text-xs w-7 shrink-0">{b.broker_code}</span>
                      <span className={cn("text-[9px] px-1 py-0.5 rounded border w-7 text-center shrink-0", brokerTypeCls(b.broker_type))}>
                        {b.broker_type === "Asing" ? "A" : b.broker_type === "Pemerintah" ? "P" : "L"}
                      </span>
                      <div className="flex-1 bg-[var(--muted)]/20 rounded-full h-3 overflow-hidden">
                        <div className="h-full bg-green-500/70 rounded-full" style={{ width: `${(b.net_value / maxAbs) * 100}%` }} />
                      </div>
                      <span className="text-[11px] text-green-400 font-medium w-14 text-right shrink-0 tabular-nums">
                        +{fmtBrokerVal(b.net_value)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div>
              <p className="text-[10px] font-semibold text-red-400/80 uppercase tracking-wide mb-2">Top Net Sell</p>
              {sellers.length === 0 ? <p className="text-xs text-[var(--muted-foreground)]">—</p> : (
                <div className="space-y-1.5">
                  {sellers.map((b: BrokerRow) => (
                    <div key={b.broker_code} className="flex items-center gap-1.5">
                      <span className="font-mono font-bold text-xs w-7 shrink-0">{b.broker_code}</span>
                      <span className={cn("text-[9px] px-1 py-0.5 rounded border w-7 text-center shrink-0", brokerTypeCls(b.broker_type))}>
                        {b.broker_type === "Asing" ? "A" : b.broker_type === "Pemerintah" ? "P" : "L"}
                      </span>
                      <div className="flex-1 bg-[var(--muted)]/20 rounded-full h-3 overflow-hidden">
                        <div className="h-full bg-red-500/70 rounded-full" style={{ width: `${(Math.abs(b.net_value) / maxAbs) * 100}%` }} />
                      </div>
                      <span className="text-[11px] text-red-400 font-medium w-14 text-right shrink-0 tabular-nums">
                        -{fmtBrokerVal(Math.abs(b.net_value))}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

// Color map for IDX CA badge colors → Tailwind classes
const CA_COLOR_MAP: Record<string, { bg: string; text: string; border: string }> = {
  teal:    { bg: "bg-teal-500/15",   text: "text-teal-400",   border: "border-teal-500/30" },
  orange:  { bg: "bg-orange-500/15", text: "text-orange-400", border: "border-orange-500/30" },
  blue:    { bg: "bg-blue-500/15",   text: "text-blue-400",   border: "border-blue-500/30" },
  cyan:    { bg: "bg-cyan-500/15",   text: "text-cyan-400",   border: "border-cyan-500/30" },
  purple:  { bg: "bg-purple-500/15", text: "text-purple-400", border: "border-purple-500/30" },
  green:   { bg: "bg-green-500/15",  text: "text-green-400",  border: "border-green-500/30" },
  yellow:  { bg: "bg-yellow-500/15", text: "text-yellow-400", border: "border-yellow-500/30" },
  pink:    { bg: "bg-pink-500/15",   text: "text-pink-400",   border: "border-pink-500/30" },
  red:     { bg: "bg-red-500/15",    text: "text-red-400",    border: "border-red-500/30" },
  indigo:  { bg: "bg-indigo-500/15", text: "text-indigo-400", border: "border-indigo-500/30" },
  violet:  { bg: "bg-violet-500/15", text: "text-violet-400", border: "border-violet-500/30" },
  gray:    { bg: "bg-gray-500/15",   text: "text-gray-400",   border: "border-gray-500/30" },
  emerald: { bg: "bg-emerald-500/15",text: "text-emerald-400",border: "border-emerald-500/30" },
};

function IdxCaBadge({ color, label }: { color: string; label: string }) {
  const cls = CA_COLOR_MAP[color] ?? CA_COLOR_MAP.gray;
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-medium border ${cls.bg} ${cls.text} ${cls.border}`}>
      {label}
    </span>
  );
}

function CorporateActionsPanel({ data }: { data: CorporateActions }) {
  const [showAllDiv, setShowAllDiv] = useState(false);
  const [showAllIdx, setShowAllIdx] = useState(false);
  const visibleDivs = showAllDiv ? data.dividends : data.dividends.slice(0, 8);
  const idxEvents = data.idx_events ?? [];
  const visibleIdx = showAllIdx ? idxEvents : idxEvents.slice(0, 15);

  return (
    <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-4 space-y-4">
      <h3 className="font-semibold text-sm">Corporate Actions</h3>

      {/* Calendar / upcoming */}
      {(data.calendar.next_earnings || data.calendar.ex_dividend_date) && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
          {data.calendar.next_earnings && (
            <div className="bg-blue-500/10 border border-blue-500/20 rounded-lg p-2.5">
              <p className="text-[var(--muted-foreground)] text-[10px] mb-0.5">Next Earnings</p>
              <p className="font-semibold text-blue-400">{data.calendar.next_earnings}</p>
            </div>
          )}
          {data.calendar.ex_dividend_date && (
            <div className="bg-yellow-500/10 border border-yellow-500/20 rounded-lg p-2.5">
              <p className="text-[var(--muted-foreground)] text-[10px] mb-0.5">Ex-Dividend Date</p>
              <p className="font-semibold text-yellow-400">{data.calendar.ex_dividend_date}</p>
            </div>
          )}
          {data.calendar.eps_estimate != null && (
            <div className="bg-[var(--muted)]/50 border border-[var(--border)] rounded-lg p-2.5">
              <p className="text-[var(--muted-foreground)] text-[10px] mb-0.5">EPS Estimate</p>
              <p className="font-semibold">{formatNumber(data.calendar.eps_estimate)}</p>
            </div>
          )}
          {data.calendar.revenue_estimate != null && (
            <div className="bg-[var(--muted)]/50 border border-[var(--border)] rounded-lg p-2.5">
              <p className="text-[var(--muted-foreground)] text-[10px] mb-0.5">Rev. Estimate</p>
              <p className="font-semibold">{formatMarketCap(data.calendar.revenue_estimate)}</p>
            </div>
          )}
        </div>
      )}

      {/* IDX CA Events (all types) */}
      {idxEvents.length > 0 && (
        <div>
          <p className="text-xs text-[var(--muted-foreground)] mb-2 font-medium">
            Aksi Korporasi IDX (3 tahun terakhir)
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[var(--border)] text-[var(--muted-foreground)]">
                  <th className="text-left py-1.5 pr-3 w-24">Tanggal</th>
                  <th className="text-left py-1.5 pr-3">Jenis</th>
                  <th className="text-left py-1.5">Detail</th>
                </tr>
              </thead>
              <tbody>
                {visibleIdx.map((ev, i) => (
                  <tr key={`${ev.date}-${ev.type_raw}-${i}`} className="border-b border-[var(--border)]/40">
                    <td className="py-1.5 pr-3 text-[var(--muted-foreground)] whitespace-nowrap">{ev.date}</td>
                    <td className="py-1.5 pr-3">
                      <IdxCaBadge color={ev.color} label={ev.type} />
                    </td>
                    <td className="py-1.5 text-[var(--muted-foreground)]">
                      {ev.ratio && <span className="font-medium text-[var(--foreground)] mr-2">{ev.ratio}</span>}
                      {ev.detail && <span className="text-[10px]">{ev.detail}</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {idxEvents.length > 15 && (
            <button
              onClick={() => setShowAllIdx(!showAllIdx)}
              className="mt-2 flex items-center gap-1 text-xs text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
            >
              {showAllIdx
                ? <><ChevronUp size={12} /> Show less</>
                : <><ChevronDown size={12} /> Show all {idxEvents.length} events</>}
            </button>
          )}
        </div>
      )}

      {/* yfinance Stock Splits (fallback / supplement) */}
      {data.splits.length > 0 && idxEvents.filter(e => e.type === "Stock Split").length === 0 && (
        <div>
          <p className="text-xs text-[var(--muted-foreground)] mb-2 font-medium flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-orange-400 inline-block" /> Stock Splits
          </p>
          <div className="flex flex-wrap gap-2">
            {data.splits.map((s) => (
              <div key={s.date} className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-orange-500/10 border border-orange-500/20 text-xs">
                <span className="text-orange-400 font-bold">{s.label}</span>
                <span className="text-[var(--muted-foreground)]">{s.date}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* yfinance Dividends (fallback if no IDX events) */}
      {data.dividends.length > 0 && idxEvents.filter(e => e.type === "Dividen Saham").length === 0 && (
        <div>
          <p className="text-xs text-[var(--muted-foreground)] mb-2 font-medium flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-yellow-400 inline-block" /> Dividend History (per share, IDR)
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[var(--border)] text-[var(--muted-foreground)]">
                  <th className="text-left py-1.5 pr-4">Date</th>
                  <th className="text-right">Amount (IDR)</th>
                </tr>
              </thead>
              <tbody>
                {visibleDivs.map((d) => (
                  <tr key={d.date} className="border-b border-[var(--border)]/40">
                    <td className="py-1.5 pr-4 text-[var(--muted-foreground)]">{d.date}</td>
                    <td className="text-right font-medium text-yellow-400">{formatNumber(d.amount ?? 0)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {data.dividends.length > 8 && (
            <button
              onClick={() => setShowAllDiv(!showAllDiv)}
              className="mt-2 flex items-center gap-1 text-xs text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
            >
              {showAllDiv
                ? <><ChevronUp size={12} /> Show less</>
                : <><ChevronDown size={12} /> Show all {data.dividends.length} dividends</>}
            </button>
          )}
        </div>
      )}
    </div>
  );
}