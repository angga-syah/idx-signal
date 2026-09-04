"use client";

import { useEffect, useRef, useState } from "react";
import {
  api, MarketBreadth, MarketCondition, BreadthBar, IhsgBar,
  MarketForeignFlowBar, MarketNews, AiNewsSource, BreadthDetailBar,
} from "@/lib/api";
import { cn } from "@/lib/utils";
import { Globe, RefreshCw } from "lucide-react";
import {
  createChart, ColorType, CrosshairMode, LineStyle,
  type IChartApi, type Time,
} from "lightweight-charts";

const PERIODS = [
  { key: "1m", label: "1 Bln", days: 30 },
  { key: "3m", label: "3 Bln", days: 90 },
  { key: "6m", label: "6 Bln", days: 180 },
  { key: "1y", label: "1 Thn", days: 365 },
];
const AGGS = [
  { key: "D", label: "Harian" },
  { key: "W", label: "Mingguan" },
  { key: "M", label: "Bulanan" },
];
const EMA_OPTS = [
  { p: 20,  color: "#facc15" },
  { p: 50,  color: "#f472b6" },
  { p: 200, color: "#fb923c" },
];

// ── Helpers ────────────────────────────────────────────────────────────────
function weekKey(d: string): string {
  const dt = new Date(d + "T00:00:00Z");
  const day = dt.getUTCDay();
  dt.setUTCDate(dt.getUTCDate() + (day === 0 ? -6 : 1 - day));
  return dt.toISOString().slice(0, 10);
}
function aggregateBreadth(data: BreadthBar[], agg: string): BreadthBar[] {
  if (agg === "D") return data;
  const m = new Map<string, BreadthBar>();
  for (const d of data) {
    const k = agg === "W" ? weekKey(d.date) : d.date.slice(0, 7) + "-01";
    if (!m.has(k)) m.set(k, { date: k, advance: 0, decline: 0, unchanged: 0, total: 0, ad_ratio: null });
    const g = m.get(k)!;
    g.advance += d.advance; g.decline += d.decline;
    g.unchanged += d.unchanged; g.total += d.total;
    g.ad_ratio = g.decline > 0 ? Math.round((g.advance / g.decline) * 100) / 100 : null;
  }
  return Array.from(m.values()).sort((a, b) => a.date.localeCompare(b.date));
}
function aggregateIhsg(data: IhsgBar[], agg: string): IhsgBar[] {
  if (agg === "D") return data;
  const m = new Map<string, IhsgBar>();
  for (const d of data) {
    const k = agg === "W" ? weekKey(d.date) : d.date.slice(0, 7) + "-01";
    if (!m.has(k)) { m.set(k, { ...d, date: k }); }
    else {
      const g = m.get(k)!;
      g.close = d.close; g.high = Math.max(g.high, d.high);
      g.low = Math.min(g.low, d.low); g.volume += d.volume;
    }
  }
  return Array.from(m.values()).sort((a, b) => a.date.localeCompare(b.date));
}
function aggregateForeignFlow(data: MarketForeignFlowBar[], agg: string): MarketForeignFlowBar[] {
  if (agg === "D") return data;
  const m = new Map<string, MarketForeignFlowBar>();
  for (const d of data) {
    const k = agg === "W" ? weekKey(d.date) : d.date.slice(0, 7) + "-01";
    if (!m.has(k)) m.set(k, { date: k, foreign_buy: 0, foreign_sell: 0, net_foreign: 0 });
    const g = m.get(k)!;
    g.foreign_buy += d.foreign_buy; g.foreign_sell += d.foreign_sell; g.net_foreign += d.net_foreign;
  }
  return Array.from(m.values()).sort((a, b) => a.date.localeCompare(b.date));
}
function aggregateBreadthDetail(data: BreadthDetailBar[], agg: string): BreadthDetailBar[] {
  if (agg === "D") return data;
  const m = new Map<string, BreadthDetailBar>();
  for (const d of data) {
    const k = agg === "W" ? weekKey(d.date) : d.date.slice(0, 7) + "-01";
    if (!m.has(k)) m.set(k, { date: k, new_high: 0, new_low: 0 });
    const g = m.get(k)!;
    g.new_high += d.new_high; g.new_low += d.new_low;
  }
  return Array.from(m.values()).sort((a, b) => a.date.localeCompare(b.date));
}
function computeEMA(data: IhsgBar[], period: number): { date: string; value: number }[] {
  if (data.length < period) return [];
  const k = 2 / (period + 1);
  const result: { date: string; value: number }[] = [];
  let ema = data.slice(0, period).reduce((s, d) => s + d.close, 0) / period;
  result.push({ date: data[period - 1].date, value: Math.round(ema) });
  for (let i = period; i < data.length; i++) {
    ema = data[i].close * k + ema * (1 - k);
    result.push({ date: data[i].date, value: Math.round(ema) });
  }
  return result;
}
function computeRollingVol(data: IhsgBar[], window = 20): { date: string; vol: number }[] {
  if (data.length < window + 1) return [];
  const result: { date: string; vol: number }[] = [];
  for (let i = window; i < data.length; i++) {
    const logRets: number[] = [];
    for (let j = i - window + 1; j <= i; j++) {
      if (data[j - 1].close > 0) logRets.push(Math.log(data[j].close / data[j - 1].close));
    }
    if (logRets.length < 2) continue;
    const mean = logRets.reduce((a, b) => a + b, 0) / logRets.length;
    const variance = logRets.reduce((s, r) => s + (r - mean) ** 2, 0) / (logRets.length - 1);
    result.push({ date: data[i].date, vol: Math.round(Math.sqrt(variance * 252) * 1000) / 10 });
  }
  return result;
}

const fmtN   = (n: number) => n.toLocaleString("id-ID");
const fmtPct = (n: number | null | undefined) =>
  n == null ? "—" : (n >= 0 ? "+" : "") + n.toFixed(2) + "%";
const fmtVol = (n: number) => {
  if (n >= 1e9)  return (n / 1e9).toFixed(2) + " M";
  if (n >= 1e6)  return (n / 1e6).toFixed(1) + " Jt";
  return n.toLocaleString("id-ID");
};
const fmtB = (n: number) => {
  const abs = Math.abs(n), sign = n >= 0 ? "+" : "-";
  if (abs >= 1e12) return sign + (abs / 1e12).toFixed(2) + " T";
  if (abs >= 1e9)  return sign + (abs / 1e9).toFixed(1) + " M";
  return sign + (abs / 1e6).toFixed(0) + " Jt";
};
const COND_COLOR: Record<string, string> = {
  green: "text-green-400", yellow: "text-yellow-400",
  orange: "text-orange-400", red: "text-red-400", gray: "text-[var(--muted-foreground)]",
};
const SENTIMENT_STYLE: Record<string, { badge: string; dot: string }> = {
  Positif: { badge: "bg-green-500/15 text-green-400 border-green-500/30", dot: "bg-green-400" },
  Negatif: { badge: "bg-red-500/15 text-red-400 border-red-500/30", dot: "bg-red-400" },
  Netral:  { badge: "bg-yellow-500/15 text-yellow-400 border-yellow-500/30", dot: "bg-yellow-400" },
};
function getVolZone(vol: number) {
  if (vol < 12) return { label: "Rendah", color: "text-green-400", badge: "bg-green-500/15 text-green-400 border-green-500/30", dot: "bg-green-400", desc: "Pasar tenang — tren lebih mudah terbentuk" };
  if (vol < 20) return { label: "Sedang", color: "text-yellow-400", badge: "bg-yellow-500/15 text-yellow-400 border-yellow-500/30", dot: "bg-yellow-400", desc: "Volatilitas normal — waspadai ayunan harga" };
  return { label: "Tinggi", color: "text-red-400", badge: "bg-red-500/15 text-red-400 border-red-500/30", dot: "bg-red-400", desc: "Pasar bergejolak — kecilkan posisi & perketat SL" };
}

// ── Page ───────────────────────────────────────────────────────────────────
export default function MarketPage() {
  // Refs
  const chartRef        = useRef<HTMLDivElement>(null);
  const chartApiRef     = useRef<IChartApi | null>(null);
  const chartTooltipRef = useRef<HTMLDivElement>(null);
  const ffChartRef      = useRef<HTMLDivElement>(null);
  const ffChartApiRef   = useRef<IChartApi | null>(null);
  const ffTooltipRef    = useRef<HTMLDivElement>(null);
  const hhRef           = useRef<HTMLDivElement>(null);
  const hhApiRef        = useRef<IChartApi | null>(null);
  const hhTooltipRef    = useRef<HTMLDivElement>(null);
  const volRef          = useRef<HTMLDivElement>(null);
  const volApiRef       = useRef<IChartApi | null>(null);
  const volTooltipRef   = useRef<HTMLDivElement>(null);

  // State
  const [periodKey, setPeriodKey] = useState("3m");
  const [agg, setAgg] = useState("D");
  const [enabledEMAs, setEnabledEMAs] = useState<Set<number>>(new Set([20, 50]));
  const [showVolume, setShowVolume] = useState(false);
  const [breadthData, setBreadthData] = useState<MarketBreadth | null>(null);
  const [condition, setCondition] = useState<MarketCondition | null>(null);
  const [loading, setLoading] = useState(true);
  const [ihsgBar, setIhsgBar]   = useState<IhsgBar | null>(null);
  const [crosshairB, setCrosshairB] = useState<BreadthBar | null>(null);

  const [ffPeriodKey, setFfPeriodKey] = useState("3m");
  const [ffAgg, setFfAgg] = useState("D");
  const [ffData, setFfData] = useState<MarketForeignFlowBar[]>([]);
  const [ffLoading, setFfLoading] = useState(true);
  const [ffBar, setFfBar] = useState<(MarketForeignFlowBar & { cumulative?: number }) | null>(null);

  const [bdData, setBdData] = useState<BreadthDetailBar[]>([]);
  const [bdLoading, setBdLoading] = useState(true);
  const [bdBar, setBdBar] = useState<BreadthDetailBar | null>(null);
  const [volBar, setVolBar] = useState<{ date: string; vol: number } | null>(null);

  const [marketNews, setMarketNews] = useState<MarketNews | null>(null);
  const [newsLoading, setNewsLoading] = useState(true);
  const [newsRefreshing, setNewsRefreshing] = useState(false);

  const days   = PERIODS.find(p => p.key === periodKey)?.days ?? 90;
  const ffDays = PERIODS.find(p => p.key === ffPeriodKey)?.days ?? 90;

  // ── Fetches ───────────────────────────────────────────────────────────────
  useEffect(() => {
    setLoading(true); setBreadthData(null);
    Promise.all([api.getMarketBreadth(days), api.getMarketCondition()])
      .then(([b, c]) => { setBreadthData(b); setCondition(c); })
      .catch(console.error).finally(() => setLoading(false));
  }, [days]);

  useEffect(() => {
    setFfLoading(true);
    api.getMarketForeignFlow(ffDays).then(setFfData).catch(console.error).finally(() => setFfLoading(false));
  }, [ffDays]);

  useEffect(() => {
    setBdLoading(true);
    api.getMarketBreadthDetail(days).then(setBdData).catch(console.error).finally(() => setBdLoading(false));
  }, [days]);

  useEffect(() => {
    setNewsLoading(true);
    api.getMarketNews().then(setMarketNews).catch(console.error).finally(() => setNewsLoading(false));
  }, []);

  // ── IHSG chart ────────────────────────────────────────────────────────────
  useEffect(() => {
    if (!chartRef.current || !breadthData) return;
    if (chartApiRef.current) { chartApiRef.current.remove(); chartApiRef.current = null; }

    const ihsgAgg = aggregateIhsg(breadthData.ihsg, agg);
    const bAgg    = aggregateBreadth(breadthData.breadth, agg);
    if (!ihsgAgg.length) return;

    const hasVol   = showVolume && ihsgAgg.some(d => d.volume > 0);
    const isMobile = window.innerWidth < 768;
    const chartH   = isMobile ? 420 : 560;

    const breadthTop = hasVol ? 0.82 : 0.72;
    const volTop     = 0.62;
    const volBottom  = 0.27;

    const chart = createChart(chartRef.current, {
      layout: { background: { type: ColorType.Solid, color: "#141414" }, textColor: "#a3a3a3" },
      grid: { vertLines: { color: "#1e1e1e" }, horzLines: { color: "#1e1e1e" } },
      crosshair: { mode: CrosshairMode.Normal },
      rightPriceScale: { borderColor: "#262626" },
      timeScale: { borderColor: "#262626", timeVisible: false },
      width: chartRef.current.clientWidth,
      height: chartH,
    });
    chartApiRef.current = chart;

    const candleSeries = chart.addCandlestickSeries({
      upColor: "#22c55e", downColor: "#ef4444",
      borderUpColor: "#22c55e", borderDownColor: "#ef4444",
      wickUpColor: "#22c55e", wickDownColor: "#ef4444",
      priceFormat: { type: "price", precision: 0, minMove: 1 },
    });
    candleSeries.setData(ihsgAgg.map(d => ({
      time: d.date as Time, open: d.open, high: d.high, low: d.low, close: d.close,
    })));

    const emaSeries: Map<number, any> = new Map();
    for (const { p, color } of EMA_OPTS) {
      if (!enabledEMAs.has(p)) continue;
      const emaData = computeEMA(ihsgAgg, p);
      if (!emaData.length) continue;
      const s = chart.addLineSeries({
        color, lineWidth: p === 200 ? 2 : 1,
        priceFormat: { type: "price", precision: 0, minMove: 1 },
        crosshairMarkerVisible: false, lastValueVisible: true, priceLineVisible: false,
      });
      s.setData(emaData.map(d => ({ time: d.date as Time, value: d.value })));
      emaSeries.set(p, s);
    }

    let volSeries: any = null;
    if (hasVol) {
      volSeries = chart.addHistogramSeries({ priceScaleId: "vol", priceFormat: { type: "volume" } });
      volSeries.setData(ihsgAgg.map(d => ({
        time: d.date as Time, value: d.volume,
        color: d.close >= d.open ? "rgba(34,197,94,0.5)" : "rgba(239,68,68,0.5)",
      })));
      chart.priceScale("vol").applyOptions({ scaleMargins: { top: volTop, bottom: volBottom }, borderColor: "#262626" });
    }

    const advSeries = chart.addHistogramSeries({ priceScaleId: "breadth", priceFormat: { type: "volume" } });
    advSeries.setData(bAgg.map(d => ({ time: d.date as Time, value: d.advance, color: "rgba(34,197,94,0.55)" })));
    const decSeries = chart.addHistogramSeries({ priceScaleId: "breadth", priceFormat: { type: "volume" } });
    decSeries.setData(bAgg.map(d => ({ time: d.date as Time, value: -d.decline, color: "rgba(239,68,68,0.55)" })));
    chart.priceScale("breadth").applyOptions({ scaleMargins: { top: breadthTop, bottom: 0 }, borderColor: "#262626" });

    chart.subscribeCrosshairMove((param) => {
      const tooltip = chartTooltipRef.current;
      if (!param.time || !param.point) {
        if (tooltip) tooltip.style.display = "none";
        setIhsgBar(ihsgAgg.at(-1) ?? null); setCrosshairB(bAgg.at(-1) ?? null);
        return;
      }
      const dateStr = param.time as string;
      const bar = ihsgAgg.find(x => x.date === dateStr);
      const b   = bAgg.find(x => x.date === dateStr);
      setIhsgBar(bar ?? null); setCrosshairB(b ?? null);

      if (bar && tooltip) {
        const isUp   = bar.close >= bar.open;
        const chg    = bar.close - bar.open;
        const chgPct = bar.open > 0 ? (chg / bar.open) * 100 : 0;
        const adv    = b?.advance ?? 0;
        const dec    = b?.decline ?? 0;
        const adR    = dec > 0 ? (adv / dec).toFixed(2) : "∞";
        const emaLines: string[] = [];
        for (const { p, color } of EMA_OPTS) {
          const s = emaSeries.get(p);
          if (!s) continue;
          const v = (param.seriesData.get(s) as any)?.value;
          if (v != null) emaLines.push(`<span style="color:${color}">EMA${p} ${v.toLocaleString("id-ID")}</span>`);
        }
        tooltip.innerHTML = `
          <div class="text-xs text-[#666] mb-1.5">${dateStr}</div>
          <div class="space-y-1">
            <div class="flex items-center gap-2">
              <span class="font-bold text-sm ${isUp ? "text-green-400" : "text-red-400"}">${bar.close.toLocaleString("id-ID")}</span>
              <span class="text-xs ${isUp ? "text-green-400" : "text-red-400"}">${isUp ? "+" : ""}${chgPct.toFixed(2)}%</span>
            </div>
            <div class="text-xs text-[#888] flex gap-2 flex-wrap">
              <span>O <span class="text-[#ccc]">${bar.open.toLocaleString("id-ID")}</span></span>
              <span>H <span class="text-green-400">${bar.high.toLocaleString("id-ID")}</span></span>
              <span>L <span class="text-red-400">${bar.low.toLocaleString("id-ID")}</span></span>
              ${bar.volume > 0 ? `<span>Vol <span class="text-[#ccc]">${fmtVol(bar.volume)}</span></span>` : ""}
            </div>
            ${emaLines.length ? `<div class="text-xs flex gap-2 flex-wrap">${emaLines.join("")}</div>` : ""}
            <div class="text-xs flex gap-2 pt-0.5 border-t border-[#2a2a2a]">
              <span class="text-green-400">▲ ${adv.toLocaleString("id-ID")}</span>
              <span class="text-red-400">▼ ${dec.toLocaleString("id-ID")}</span>
              <span class="text-[#888]">A/D ${adR}</span>
            </div>
          </div>`;
        tooltip.style.display = "block";
        const cw   = chartRef.current?.clientWidth ?? 0;
        const left = param.point.x + 14;
        tooltip.style.left = (left + 200 > cw ? param.point.x - 210 : left) + "px";
        tooltip.style.top  = Math.max(0, param.point.y - 20) + "px";
      }
    });

    setIhsgBar(ihsgAgg.at(-1) ?? null);
    setCrosshairB(bAgg.at(-1) ?? null);
    chart.timeScale().fitContent();
    const onResize = () => {
      if (chartRef.current && chartApiRef.current)
        chartApiRef.current.applyOptions({ width: chartRef.current.clientWidth });
    };
    window.addEventListener("resize", onResize);
    return () => { window.removeEventListener("resize", onResize); chart.remove(); chartApiRef.current = null; };
  }, [breadthData, agg, enabledEMAs, showVolume]);

  // ── Foreign Flow chart ────────────────────────────────────────────────────
  useEffect(() => {
    if (!ffChartRef.current || !ffData.length) return;
    if (ffChartApiRef.current) { ffChartApiRef.current.remove(); ffChartApiRef.current = null; }

    const data = aggregateForeignFlow(ffData, ffAgg);
    if (!data.length) return;

    let cum = 0;
    const cumData = data.map(d => { cum += d.net_foreign; return { date: d.date, value: cum }; });

    const chart = createChart(ffChartRef.current, {
      layout: { background: { type: ColorType.Solid, color: "#141414" }, textColor: "#a3a3a3" },
      grid: { vertLines: { color: "#1e1e1e" }, horzLines: { color: "#1e1e1e" } },
      crosshair: { mode: CrosshairMode.Normal },
      rightPriceScale: { borderColor: "#262626" },
      leftPriceScale: { visible: true, borderColor: "#262626" },
      timeScale: { borderColor: "#262626", timeVisible: false },
      width: ffChartRef.current.clientWidth,
      height: window.innerWidth < 768 ? 300 : 360,
    });
    ffChartApiRef.current = chart;

    const fmtY = (v: number) => {
      const abs = Math.abs(v), sign = v >= 0 ? "+" : "-";
      if (abs >= 1e12) return sign + (abs / 1e12).toFixed(1) + "T";
      if (abs >= 1e9)  return sign + (abs / 1e9).toFixed(1) + "M";
      return sign + (abs / 1e6).toFixed(0) + "Jt";
    };

    const barSeries = chart.addHistogramSeries({
      priceFormat: { type: "custom", formatter: fmtY, minMove: 1e8 },
    });
    barSeries.setData(data.map(d => ({
      time: d.date as Time, value: d.net_foreign,
      color: d.net_foreign >= 0 ? "rgba(34,197,94,0.75)" : "rgba(239,68,68,0.75)",
    })));

    const cumSeries = chart.addLineSeries({
      priceScaleId: "left", color: "#60a5fa", lineWidth: 2,
      crosshairMarkerVisible: true, crosshairMarkerRadius: 3,
      priceFormat: { type: "custom", formatter: fmtY, minMove: 1e8 },
      lastValueVisible: true, priceLineVisible: false,
    });
    cumSeries.setData(cumData.map(d => ({ time: d.date as Time, value: d.value })));

    chart.subscribeCrosshairMove((param) => {
      const tooltip = ffTooltipRef.current;
      if (!param.time || !param.point) {
        if (tooltip) tooltip.style.display = "none";
        const last = data.at(-1);
        setFfBar(last ? { ...last, cumulative: cumData.at(-1)?.value } : null);
        return;
      }
      const dateStr = param.time as string;
      const bar  = data.find(x => x.date === dateStr);
      const cumV = cumData.find(x => x.date === dateStr)?.value;
      if (bar) setFfBar({ ...bar, cumulative: cumV });

      if (bar && tooltip) {
        const isNet = bar.net_foreign >= 0;
        tooltip.innerHTML = `
          <div class="text-xs text-[#666] mb-1.5">${dateStr}</div>
          <div class="space-y-1 text-xs">
            <div class="flex items-center gap-2">
              <span class="font-bold ${isNet ? "text-green-400" : "text-red-400"}">${fmtB(bar.net_foreign)}</span>
              <span class="text-[#888]">net asing</span>
            </div>
            <div class="flex gap-3 text-[#888]">
              <span>Buy <span class="text-green-400">${fmtB(bar.foreign_buy)}</span></span>
              <span>Sell <span class="text-red-400">${fmtB(bar.foreign_sell)}</span></span>
            </div>
            ${cumV != null ? `<div class="text-[#888] pt-0.5 border-t border-[#2a2a2a]">Kumulatif <span class="${cumV >= 0 ? "text-blue-400" : "text-orange-400"}">${fmtB(cumV)}</span></div>` : ""}
          </div>`;
        tooltip.style.display = "block";
        const cw = ffChartRef.current?.clientWidth ?? 0;
        const left = param.point.x + 14;
        tooltip.style.left = (left + 180 > cw ? param.point.x - 190 : left) + "px";
        tooltip.style.top  = Math.max(0, param.point.y - 20) + "px";
      }
    });

    const last = data.at(-1);
    setFfBar(last ? { ...last, cumulative: cumData.at(-1)?.value } : null);
    chart.timeScale().fitContent();
    const onResize = () => {
      if (ffChartRef.current && ffChartApiRef.current)
        ffChartApiRef.current.applyOptions({ width: ffChartRef.current.clientWidth });
    };
    window.addEventListener("resize", onResize);
    return () => { window.removeEventListener("resize", onResize); chart.remove(); ffChartApiRef.current = null; };
  }, [ffData, ffAgg]);

  // ── 52-Week High/Low chart ────────────────────────────────────────────────
  useEffect(() => {
    if (!hhRef.current || !bdData.length) return;
    if (hhApiRef.current) { hhApiRef.current.remove(); hhApiRef.current = null; }

    const data = aggregateBreadthDetail(bdData, agg);
    if (!data.length) return;
    setBdBar(data.at(-1) ?? null);

    const chart = createChart(hhRef.current, {
      layout: { background: { type: ColorType.Solid, color: "#141414" }, textColor: "#a3a3a3" },
      grid: { vertLines: { color: "#1e1e1e" }, horzLines: { color: "#1e1e1e" } },
      crosshair: { mode: CrosshairMode.Normal },
      rightPriceScale: { borderColor: "#262626" },
      timeScale: { borderColor: "#262626", timeVisible: false },
      width: hhRef.current.clientWidth,
      height: 200,
    });
    hhApiRef.current = chart;

    const highSeries = chart.addHistogramSeries({ priceFormat: { type: "volume" } });
    highSeries.setData(data.map(d => ({
      time: d.date as Time, value: d.new_high, color: "rgba(34,197,94,0.80)",
    })));
    const lowSeries = chart.addHistogramSeries({ priceFormat: { type: "volume" } });
    lowSeries.setData(data.map(d => ({
      time: d.date as Time, value: -d.new_low, color: "rgba(239,68,68,0.80)",
    })));

    chart.subscribeCrosshairMove((param) => {
      const tooltip = hhTooltipRef.current;
      if (!param.time || !param.point) {
        if (tooltip) tooltip.style.display = "none";
        setBdBar(data.at(-1) ?? null);
        return;
      }
      const dateStr = param.time as string;
      const bar = data.find(x => x.date === dateStr);
      if (bar) setBdBar(bar);

      if (bar && tooltip) {
        const net = bar.new_high - bar.new_low;
        tooltip.innerHTML = `
          <div class="text-xs text-[#666] mb-1">${dateStr}</div>
          <div class="space-y-0.5 text-xs">
            <div><span class="text-green-400">▲ ${bar.new_high}</span> <span class="text-[#888]">New High</span></div>
            <div><span class="text-red-400">▼ ${bar.new_low}</span> <span class="text-[#888]">New Low</span></div>
            <div class="pt-0.5 border-t border-[#2a2a2a] text-[#888]">Net <span class="${net >= 0 ? "text-green-400" : "text-red-400"}">${net >= 0 ? "+" : ""}${net}</span></div>
          </div>`;
        tooltip.style.display = "block";
        const cw = hhRef.current?.clientWidth ?? 0;
        const left = param.point.x + 14;
        tooltip.style.left = (left + 150 > cw ? param.point.x - 160 : left) + "px";
        tooltip.style.top  = Math.max(0, param.point.y - 20) + "px";
      }
    });

    chart.timeScale().fitContent();
    const onResize = () => {
      if (hhRef.current && hhApiRef.current)
        hhApiRef.current.applyOptions({ width: hhRef.current.clientWidth });
    };
    window.addEventListener("resize", onResize);
    return () => { window.removeEventListener("resize", onResize); chart.remove(); hhApiRef.current = null; };
  }, [bdData, agg]);

  // ── Volatility chart ──────────────────────────────────────────────────────
  useEffect(() => {
    if (!volRef.current || !breadthData) return;
    if (volApiRef.current) { volApiRef.current.remove(); volApiRef.current = null; }

    // Always compute from raw daily IHSG (not aggregated) for accuracy
    const rawVol = computeRollingVol(breadthData.ihsg, 20);
    if (rawVol.length < 5) return;

    // Filter to display period
    const cutoffStr = new Date(Date.now() - days * 86400000).toISOString().slice(0, 10);
    const displayVol = rawVol.filter(d => d.date >= cutoffStr);
    if (!displayVol.length) return;
    setVolBar(displayVol.at(-1) ?? null);

    const chart = createChart(volRef.current, {
      layout: { background: { type: ColorType.Solid, color: "#141414" }, textColor: "#a3a3a3" },
      grid: { vertLines: { color: "#1e1e1e" }, horzLines: { color: "#1e1e1e" } },
      crosshair: { mode: CrosshairMode.Normal },
      rightPriceScale: { borderColor: "#262626" },
      timeScale: { borderColor: "#262626", timeVisible: false },
      width: volRef.current.clientWidth,
      height: 200,
    });
    volApiRef.current = chart;

    const areaSeries = (chart as any).addAreaSeries({
      lineColor: "#a78bfa",
      topColor: "rgba(167,139,250,0.28)",
      bottomColor: "rgba(167,139,250,0.02)",
      lineWidth: 2,
      crosshairMarkerVisible: true,
      crosshairMarkerRadius: 4,
      lastValueVisible: true,
      priceLineVisible: false,
      priceFormat: { type: "custom", formatter: (v: number) => v.toFixed(1) + "%", minMove: 0.1 },
    });
    areaSeries.setData(displayVol.map(d => ({ time: d.date as Time, value: d.vol })));

    areaSeries.createPriceLine({ price: 12, color: "#22c55e", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "Rendah" });
    areaSeries.createPriceLine({ price: 20, color: "#ef4444", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "Tinggi" });

    chart.subscribeCrosshairMove((param) => {
      const tooltip = volTooltipRef.current;
      if (!param.time || !param.point) {
        if (tooltip) tooltip.style.display = "none";
        setVolBar(displayVol.at(-1) ?? null);
        return;
      }
      const dateStr = param.time as string;
      const bar = displayVol.find(x => x.date === dateStr);
      if (bar) setVolBar(bar);

      if (bar && tooltip) {
        const z = getVolZone(bar.vol);
        tooltip.innerHTML = `
          <div class="text-xs text-[#666] mb-1">${dateStr}</div>
          <div class="flex items-center gap-2">
            <span class="font-bold text-sm ${z.color}">${bar.vol.toFixed(1)}%</span>
            <span class="text-xs ${z.color}">${z.label}</span>
          </div>
          <div class="text-xs text-[#888] mt-0.5">Volatilitas 20H (annual.)</div>`;
        tooltip.style.display = "block";
        const cw = volRef.current?.clientWidth ?? 0;
        const left = param.point.x + 14;
        tooltip.style.left = (left + 160 > cw ? param.point.x - 170 : left) + "px";
        tooltip.style.top  = Math.max(0, param.point.y - 20) + "px";
      }
    });

    chart.timeScale().fitContent();
    const onResize = () => {
      if (volRef.current && volApiRef.current)
        volApiRef.current.applyOptions({ width: volRef.current.clientWidth });
    };
    window.addEventListener("resize", onResize);
    return () => { window.removeEventListener("resize", onResize); chart.remove(); volApiRef.current = null; };
  }, [breadthData, days]);

  // ── Derived ───────────────────────────────────────────────────────────────
  const lastI      = breadthData?.ihsg.at(-1);
  const prevI      = breadthData?.ihsg.at(-2);
  const delta      = lastI && prevI ? lastI.close - prevI.close : null;
  const deltaPct   = delta != null && prevI ? (delta / prevI.close) * 100 : null;
  const displayBar = ihsgBar ?? lastI;
  const displayB   = crosshairB ?? breadthData?.breadth.at(-1);
  const isToday    = displayBar?.date === lastI?.date;

  const ffAggData   = ffData.length ? aggregateForeignFlow(ffData, ffAgg) : [];
  const totalNet    = ffAggData.reduce((s, d) => s + d.net_foreign, 0);
  const netBuyDays  = ffAggData.filter(d => d.net_foreign >= 0).length;
  const netSellDays = ffAggData.filter(d => d.net_foreign < 0).length;

  const adTotal = (displayB?.advance ?? 0) + (displayB?.decline ?? 0) + (displayB?.unchanged ?? 0);
  const advPct  = adTotal > 0 ? ((displayB?.advance ?? 0) / adTotal) * 100 : 0;
  const decPct  = adTotal > 0 ? ((displayB?.decline ?? 0) / adTotal) * 100 : 0;

  const latestBd  = bdBar ?? bdData.at(-1);
  const volZone   = volBar ? getVolZone(volBar.vol) : null;

  const toggleEMA = (p: number) => {
    setEnabledEMAs(prev => { const s = new Set(prev); s.has(p) ? s.delete(p) : s.add(p); return s; });
  };

  return (
    <div className="space-y-5">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold flex items-center gap-2">
          <Globe size={22} className="text-[var(--accent-foreground)]" />
          Market Overview
        </h1>
        <p className="text-sm text-[var(--muted-foreground)] mt-0.5">IDX · Bursa Efek Indonesia</p>
      </div>

      {/* ── AI Market Brief ───────────────────────────────────────────────── */}
      <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-4">
        {newsLoading ? (
          <div className="space-y-2">
            <div className="h-4 bg-[var(--muted)] rounded animate-pulse w-1/4" />
            <div className="h-3 bg-[var(--muted)] rounded animate-pulse w-full" />
            <div className="h-3 bg-[var(--muted)] rounded animate-pulse w-5/6" />
          </div>
        ) : !marketNews?.summary ? (
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-semibold mb-0.5">AI Market Brief</p>
              <p className="text-xs text-[var(--muted-foreground)]">Belum ada brief untuk hari ini.</p>
            </div>
            <button onClick={() => { setNewsRefreshing(true); api.getMarketNews().then(setMarketNews).catch(console.error).finally(() => setNewsRefreshing(false)); }}
              disabled={newsRefreshing}
              className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg border border-[var(--border)] hover:bg-[var(--muted)] disabled:opacity-50">
              <RefreshCw size={12} className={newsRefreshing ? "animate-spin" : ""} /> Generate
            </button>
          </div>
        ) : (
          <div className="space-y-3">
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-sm font-semibold">AI Market Brief</span>
                <span className="text-xs text-[var(--muted-foreground)]">· {marketNews.news_date}</span>
                {marketNews.sentiment && (() => {
                  const s = SENTIMENT_STYLE[marketNews.sentiment] ?? SENTIMENT_STYLE["Netral"];
                  return (
                    <span className={cn("inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full border", s.badge)}>
                      <span className={cn("w-1.5 h-1.5 rounded-full", s.dot)} />{marketNews.sentiment}
                    </span>
                  );
                })()}
              </div>
              <button onClick={() => { setNewsRefreshing(true); api.getMarketNews().then(setMarketNews).catch(console.error).finally(() => setNewsRefreshing(false)); }}
                disabled={newsRefreshing} title="Refresh"
                className="text-[var(--muted-foreground)] hover:text-[var(--foreground)] disabled:opacity-50">
                <RefreshCw size={13} className={newsRefreshing ? "animate-spin" : ""} />
              </button>
            </div>
            <p className="text-sm text-[var(--muted-foreground)] whitespace-pre-line leading-relaxed">{marketNews.summary}</p>
            {marketNews.sources && marketNews.sources.length > 0 && (
              <div className="pt-2 border-t border-[var(--border)] flex flex-wrap gap-x-3 gap-y-1">
                {marketNews.sources.map((src: AiNewsSource, i: number) =>
                  src.url ? (
                    <a key={i} href={src.url} target="_blank" rel="noopener noreferrer"
                      className="text-xs text-blue-400 hover:text-blue-300 truncate max-w-[200px]">{src.title || src.url}</a>
                  ) : <span key={i} className="text-xs text-[var(--muted-foreground)] truncate max-w-[200px]">{src.title}</span>
                )}
              </div>
            )}
            {marketNews.generated_at && (
              <p className="text-xs text-[var(--muted-foreground)]">
                Dibuat: {new Date(marketNews.generated_at).toLocaleString("id-ID")}{marketNews.cached && " · cache"}
              </p>
            )}
          </div>
        )}
      </div>

      {/* ── Stats Row ─────────────────────────────────────────────────────── */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-4">
          <p className="text-xs text-[var(--muted-foreground)] mb-1">IHSG{!isToday && displayBar ? ` · ${displayBar.date}` : ""}</p>
          <p className={cn("text-2xl font-bold", (delta ?? 0) >= 0 ? "text-green-400" : "text-red-400")}>
            {displayBar ? fmtN(displayBar.close) : "—"}
          </p>
          {isToday && (
            <p className={cn("text-sm font-medium mt-0.5", (deltaPct ?? 0) >= 0 ? "text-green-400" : "text-red-400")}>
              {fmtPct(deltaPct)}
            </p>
          )}
          {displayBar && (
            <p className="text-xs text-[var(--muted-foreground)] mt-1">H {fmtN(displayBar.high)} · L {fmtN(displayBar.low)}</p>
          )}
        </div>

        <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-4">
          <p className="text-xs text-[var(--muted-foreground)] mb-1">Kondisi Pasar</p>
          <p className={cn("font-bold text-lg truncate", condition ? COND_COLOR[condition.color] : "")}>
            {condition?.label ?? "—"}
          </p>
          {condition && (
            <div className="mt-1 space-y-0.5 text-xs text-[var(--muted-foreground)]">
              {condition.drawdown_from_peak != null && <p>{fmtPct(condition.drawdown_from_peak)} dari puncak</p>}
              <p>TP ×{condition.tp_mult} · SL ×{condition.sl_mult} · {condition.hold_days}h</p>
            </div>
          )}
        </div>

        <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-4 col-span-2">
          <div className="flex items-center justify-between mb-2">
            <p className="text-xs text-[var(--muted-foreground)]">Advance / Decline</p>
            {displayB && displayB.decline > 0 && (
              <span className="text-xs font-medium">A/D {(displayB.advance / displayB.decline).toFixed(2)}</span>
            )}
          </div>
          <div className="flex items-center gap-4 mb-2">
            <div><p className="text-xs text-[var(--muted-foreground)]">Advance</p><p className="text-xl font-bold text-green-400">{displayB ? fmtN(displayB.advance) : "—"}</p></div>
            <div><p className="text-xs text-[var(--muted-foreground)]">Decline</p><p className="text-xl font-bold text-red-400">{displayB ? fmtN(displayB.decline) : "—"}</p></div>
            <div><p className="text-xs text-[var(--muted-foreground)]">Unchanged</p><p className="text-xl font-bold text-[var(--muted-foreground)]">{displayB ? fmtN(displayB.unchanged) : "—"}</p></div>
          </div>
          {adTotal > 0 && (
            <div className="flex h-2 rounded-full overflow-hidden">
              <div className="bg-green-500/80 transition-all" style={{ width: `${advPct}%` }} />
              <div className="bg-red-500/80 transition-all" style={{ width: `${decPct}%` }} />
            </div>
          )}
        </div>
      </div>

      {/* EMA + kondisi bar */}
      {condition && condition.condition !== "unknown" && (
        <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] px-4 py-2.5 flex items-center justify-between gap-4 flex-wrap">
          <div className="flex gap-4 text-xs flex-wrap">
            {[{ label: "EMA20", val: condition.ema20 }, { label: "EMA50", val: condition.ema50 }, { label: "EMA200", val: condition.ema200 }].map(({ label, val }) => (
              <span key={label} className="text-[var(--muted-foreground)]">
                {label} <span className="text-[var(--foreground)] font-medium">{val ? fmtN(val) : "—"}</span>
              </span>
            ))}
            <span className="text-[var(--muted-foreground)]">
              20H <span className={cn("font-medium", (condition.chg_20d ?? 0) >= 0 ? "text-green-400" : "text-red-400")}>{fmtPct(condition.chg_20d)}</span>
            </span>
          </div>
          <p className="text-xs text-[var(--muted-foreground)] italic">{condition.advice}</p>
        </div>
      )}

      {/* ── IHSG + Breadth Chart ──────────────────────────────────────────── */}
      <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-4">
        <div className="flex items-center justify-between flex-wrap gap-2 mb-3">
          <span className="text-sm font-semibold">IHSG + Market Breadth</span>
          <div className="flex items-center gap-2 flex-wrap">
            {EMA_OPTS.map(({ p, color }) => (
              <button key={p} onClick={() => toggleEMA(p)}
                className={cn("px-2 py-0.5 rounded text-xs font-medium border transition-colors",
                  enabledEMAs.has(p) ? "border-transparent" : "border-[var(--border)] text-[var(--muted-foreground)] bg-transparent"
                )}
                style={enabledEMAs.has(p) ? { backgroundColor: color + "30", color, borderColor: color + "60" } : {}}>
                EMA{p}
              </button>
            ))}
            <span className="text-[var(--border)]">|</span>
            <button onClick={() => setShowVolume(v => !v)}
              className={cn("px-2 py-0.5 rounded text-xs font-medium border transition-colors",
                showVolume ? "bg-sky-500/20 text-sky-300 border-sky-500/40" : "border-[var(--border)] text-[var(--muted-foreground)]")}>
              Vol
            </button>
            <span className="text-[var(--border)]">|</span>
            <div className="flex border border-[var(--border)] rounded-lg overflow-hidden text-xs">
              {AGGS.map(a => (
                <button key={a.key} onClick={() => setAgg(a.key)}
                  className={cn("px-2.5 py-1.5 transition-colors",
                    agg === a.key ? "bg-[var(--accent)] text-[var(--accent-foreground)]" : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
                  )}>{a.label}</button>
              ))}
            </div>
            <div className="flex border border-[var(--border)] rounded-lg overflow-hidden text-xs">
              {PERIODS.map(p => (
                <button key={p.key} onClick={() => setPeriodKey(p.key)}
                  className={cn("px-2.5 py-1.5 transition-colors",
                    periodKey === p.key ? "bg-[var(--accent)] text-[var(--accent-foreground)]" : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
                  )}>{p.label}</button>
              ))}
            </div>
          </div>
        </div>

        {loading ? (
          <div className="h-[560px] bg-[var(--muted)] rounded animate-pulse" />
        ) : (
          <div className="relative">
            <div ref={chartRef} className="w-full" />
            <div ref={chartTooltipRef}
              className="absolute z-10 hidden pointer-events-none bg-[#1c1c1c] border border-[#2a2a2a] rounded-xl px-3 py-2.5 shadow-xl min-w-[180px]" />
          </div>
        )}

        {displayBar && (
          <div className="mt-3 pt-3 border-t border-[var(--border)] flex items-center gap-4 flex-wrap text-xs">
            <span className="font-medium text-[var(--muted-foreground)]">{displayBar.date}</span>
            <span>O <span className="font-medium">{fmtN(displayBar.open)}</span></span>
            <span>H <span className="font-medium text-green-400">{fmtN(displayBar.high)}</span></span>
            <span>L <span className="font-medium text-red-400">{fmtN(displayBar.low)}</span></span>
            <span>C <span className={cn("font-medium", displayBar.close >= displayBar.open ? "text-green-400" : "text-red-400")}>{fmtN(displayBar.close)}</span></span>
            {displayBar.volume > 0 && <span>Vol <span className="font-medium">{fmtVol(displayBar.volume)}</span></span>}
            <div className="flex items-center gap-2 ml-auto">
              <span className="flex items-center gap-1"><span className="w-3 h-[2px] bg-[#facc15] inline-block rounded" />EMA20</span>
              <span className="flex items-center gap-1"><span className="w-3 h-[2px] bg-[#f472b6] inline-block rounded" />EMA50</span>
              <span className="flex items-center gap-1"><span className="w-3 h-[2px] bg-[#fb923c] inline-block rounded" />EMA200</span>
              <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-green-500/55" />Adv</span>
              <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-red-500/55" />Dec</span>
            </div>
          </div>
        )}
      </div>

      {/* ── Market Internals ──────────────────────────────────────────────── */}
      <div>
        <p className="text-xs font-semibold text-[var(--muted-foreground)] uppercase tracking-widest mb-3">Market Internals</p>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">

          {/* 52-Week High / Low */}
          <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-4">
            <div className="flex items-start justify-between mb-1">
              <div>
                <p className="text-sm font-semibold">52-Week High / Low</p>
                <p className="text-xs text-[var(--muted-foreground)] mt-0.5">Saham cetak rekor tertinggi / terendah 252 hari</p>
              </div>
            </div>

            {/* Stats */}
            {latestBd && (
              <div className="grid grid-cols-3 gap-2 my-3">
                <div className="bg-[var(--muted)] rounded-lg p-3 text-center">
                  <p className="text-xs text-[var(--muted-foreground)] mb-1">New High</p>
                  <p className="text-2xl font-bold text-green-400">{latestBd.new_high}</p>
                </div>
                <div className="bg-[var(--muted)] rounded-lg p-3 text-center">
                  <p className="text-xs text-[var(--muted-foreground)] mb-1">New Low</p>
                  <p className="text-2xl font-bold text-red-400">{latestBd.new_low}</p>
                </div>
                <div className="bg-[var(--muted)] rounded-lg p-3 text-center">
                  <p className="text-xs text-[var(--muted-foreground)] mb-1">Net H-L</p>
                  <p className={cn("text-2xl font-bold", (latestBd.new_high - latestBd.new_low) >= 0 ? "text-green-400" : "text-red-400")}>
                    {latestBd.new_high - latestBd.new_low >= 0 ? "+" : ""}{latestBd.new_high - latestBd.new_low}
                  </p>
                </div>
              </div>
            )}

            {bdLoading ? (
              <div className="h-[200px] bg-[var(--muted)] rounded animate-pulse" />
            ) : !bdData.length ? (
              <div className="h-[200px] flex items-center justify-center text-[var(--muted-foreground)] text-sm">Tidak ada data</div>
            ) : (
              <div className="relative">
                <div ref={hhRef} className="w-full" />
                <div ref={hhTooltipRef}
                  className="absolute z-10 hidden pointer-events-none bg-[#1c1c1c] border border-[#2a2a2a] rounded-xl px-3 py-2 shadow-xl min-w-[140px]" />
              </div>
            )}

            <div className="mt-2 flex items-center gap-4 text-xs text-[var(--muted-foreground)]">
              <span className="flex items-center gap-1.5"><span className="w-3 h-3 rounded bg-green-500/80" />New High</span>
              <span className="flex items-center gap-1.5"><span className="w-3 h-3 rounded bg-red-500/80" />New Low</span>
              <span className="text-[10px] ml-auto italic">Skala 252 hari trading (≈1 tahun)</span>
            </div>
          </div>

          {/* Volatility */}
          <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-4">
            <div className="flex items-start justify-between mb-1">
              <div>
                <p className="text-sm font-semibold">Volatilitas IHSG</p>
                <p className="text-xs text-[var(--muted-foreground)] mt-0.5">Rolling 20 hari, disetahunkan</p>
              </div>
              {volBar && volZone && (
                <span className={cn("text-xs px-2.5 py-1 rounded-full border font-medium", volZone.badge)}>
                  {volZone.label}
                </span>
              )}
            </div>

            {/* Current value */}
            {volBar && volZone && (
              <div className="my-3 flex items-end gap-3">
                <p className={cn("text-4xl font-bold tabular-nums", volZone.color)}>{volBar.vol.toFixed(1)}<span className="text-2xl">%</span></p>
                <div className="pb-0.5 space-y-0.5">
                  <div className="flex items-center gap-1.5 text-xs">
                    <span className={cn("w-1.5 h-1.5 rounded-full", volZone.dot)} />
                    <span className="text-[var(--muted-foreground)] italic">{volZone.desc}</span>
                  </div>
                  <p className="text-xs text-[var(--muted-foreground)]">{volBar.date}</p>
                </div>
              </div>
            )}

            {/* Zone legend */}
            <div className="flex items-center gap-4 text-xs text-[var(--muted-foreground)] mb-3">
              <span className="flex items-center gap-1"><span className="w-6 h-px bg-green-500 inline-block" />{"< 12% Rendah"}</span>
              <span className="flex items-center gap-1"><span className="w-6 h-px bg-red-500 inline-block" />{"> 20% Tinggi"}</span>
            </div>

            {loading ? (
              <div className="h-[200px] bg-[var(--muted)] rounded animate-pulse" />
            ) : (
              <div className="relative">
                <div ref={volRef} className="w-full" />
                <div ref={volTooltipRef}
                  className="absolute z-10 hidden pointer-events-none bg-[#1c1c1c] border border-[#2a2a2a] rounded-xl px-3 py-2 shadow-xl min-w-[150px]" />
              </div>
            )}
          </div>
        </div>
      </div>

      {/* ── Net Foreign Flow ─────────────────────────────────────────────── */}
      <div className="bg-[var(--card)] rounded-xl border border-[var(--border)] p-4">
        <div className="flex items-center justify-between flex-wrap gap-2 mb-4">
          <div className="flex items-center gap-3">
            <span className="text-sm font-semibold">Net Foreign Flow</span>
            <div className="flex items-center gap-2 text-xs text-[var(--muted-foreground)]">
              <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-green-500/75" />Net Buy</span>
              <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-red-500/75" />Net Sell</span>
              <span className="flex items-center gap-1"><span className="w-5 h-[2px] bg-blue-400 inline-block rounded" />Kumulatif</span>
            </div>
          </div>
          <div className="flex gap-2">
            <div className="flex border border-[var(--border)] rounded-lg overflow-hidden text-xs">
              {AGGS.map(a => (
                <button key={a.key} onClick={() => setFfAgg(a.key)}
                  className={cn("px-2.5 py-1.5 transition-colors",
                    ffAgg === a.key ? "bg-[var(--accent)] text-[var(--accent-foreground)]" : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
                  )}>{a.label}</button>
              ))}
            </div>
            <div className="flex border border-[var(--border)] rounded-lg overflow-hidden text-xs">
              {PERIODS.map(p => (
                <button key={p.key} onClick={() => setFfPeriodKey(p.key)}
                  className={cn("px-2.5 py-1.5 transition-colors",
                    ffPeriodKey === p.key ? "bg-[var(--accent)] text-[var(--accent-foreground)]" : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
                  )}>{p.label}</button>
              ))}
            </div>
          </div>
        </div>

        {/* FF stats */}
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3 mb-4">
          <div className="bg-[var(--muted)] rounded-lg p-3">
            <p className="text-xs text-[var(--muted-foreground)] mb-1">{ffBar?.date ? `Net · ${ffBar.date}` : "Net (terakhir)"}</p>
            <p className={cn("text-lg font-bold", (ffBar?.net_foreign ?? 0) >= 0 ? "text-green-400" : "text-red-400")}>
              {ffBar ? fmtB(ffBar.net_foreign) : "—"}
            </p>
          </div>
          <div className="bg-[var(--muted)] rounded-lg p-3">
            <p className="text-xs text-[var(--muted-foreground)] mb-1">Buy</p>
            <p className="text-lg font-bold text-green-400">{ffBar?.foreign_buy ? fmtB(ffBar.foreign_buy) : "—"}</p>
          </div>
          <div className="bg-[var(--muted)] rounded-lg p-3">
            <p className="text-xs text-[var(--muted-foreground)] mb-1">Sell</p>
            <p className="text-lg font-bold text-red-400">{ffBar?.foreign_sell ? fmtB(ffBar.foreign_sell) : "—"}</p>
          </div>
          <div className="bg-[var(--muted)] rounded-lg p-3">
            <p className="text-xs text-[var(--muted-foreground)] mb-1">Kumulatif Periode</p>
            <p className={cn("text-lg font-bold", (ffBar?.cumulative ?? totalNet) >= 0 ? "text-blue-400" : "text-orange-400")}>
              {fmtB(ffBar?.cumulative ?? totalNet)}
            </p>
          </div>
          <div className="bg-[var(--muted)] rounded-lg p-3">
            <p className="text-xs text-[var(--muted-foreground)] mb-1">Buy / Sell Days</p>
            <p className="text-lg font-bold">
              <span className="text-green-400">{netBuyDays}</span>
              <span className="text-[var(--muted-foreground)] text-sm mx-1">/</span>
              <span className="text-red-400">{netSellDays}</span>
            </p>
          </div>
        </div>

        {ffLoading ? (
          <div className="h-[360px] bg-[var(--muted)] rounded animate-pulse" />
        ) : ffData.length === 0 ? (
          <div className="h-[360px] flex items-center justify-center text-[var(--muted-foreground)] text-sm">Tidak ada data</div>
        ) : (
          <div className="relative">
            <div ref={ffChartRef} className="w-full" />
            <div ref={ffTooltipRef}
              className="absolute z-10 hidden pointer-events-none bg-[#1c1c1c] border border-[#2a2a2a] rounded-xl px-3 py-2.5 shadow-xl min-w-[160px]" />
          </div>
        )}
      </div>
    </div>
  );
}
