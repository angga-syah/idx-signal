import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatNumber(num: number | null | undefined): string {
  if (num == null) return "N/A";
  return num.toLocaleString("id-ID");
}

export function formatPrice(price: number | null | undefined): string {
  if (price == null) return "N/A";
  return `Rp ${price.toLocaleString("id-ID")}`;
}

export function formatMarketCap(mc: number | null | undefined): string {
  if (mc == null) return "N/A";
  if (mc >= 1e12) return `${(mc / 1e12).toFixed(1)} T`;
  if (mc >= 1e9) return `${(mc / 1e9).toFixed(0)} M`;
  return `${(mc / 1e6).toFixed(0)} jt`;
}

export function formatPercent(pct: number | null | undefined): string {
  if (pct == null) return "N/A";
  const sign = pct >= 0 ? "+" : "";
  return `${sign}${pct.toFixed(2)}%`;
}

export function getScoreColor(score: number): string {
  if (score >= 75) return "text-green-400";
  if (score >= 55) return "text-yellow-400";
  return "text-gray-400";
}

export function getScoreBg(score: number): string {
  if (score >= 75) return "bg-green-500/20 text-green-400";
  if (score >= 55) return "bg-yellow-500/20 text-yellow-400";
  return "bg-gray-500/20 text-gray-400";
}

export function getChangeColor(pct: number): string {
  if (pct > 0) return "text-green-400";
  if (pct < 0) return "text-red-400";
  return "text-gray-400";
}

export function formatValue(val: number): string {
  if (val >= 1e12) return `${(val / 1e12).toFixed(2)} T`;
  if (val >= 1e9) return `${(val / 1e9).toFixed(1)} M`;
  if (val >= 1e6) return `${(val / 1e6).toFixed(1)} jt`;
  if (val >= 1e3) return `${(val / 1e3).toFixed(0)} rb`;
  return val.toLocaleString("id-ID");
}

export function formatTradingValue(close: number, volumeShares: number): string {
  const val = close * volumeShares;
  if (val >= 1e12) return `${(val / 1e12).toFixed(1)} T`;
  if (val >= 1e9) return `${(val / 1e9).toFixed(1)} M`;
  if (val >= 1e6) return `${(val / 1e6).toFixed(1)} jt`;
  if (val >= 1e3) return `${(val / 1e3).toFixed(0)} rb`;
  return val.toLocaleString("id-ID");
}

export function getRiskColor(risk: string): string {
  switch (risk) {
    case "low": return "bg-green-500/20 text-green-400";
    case "medium": return "bg-yellow-500/20 text-yellow-400";
    case "high": return "bg-orange-500/20 text-orange-400";
    case "very_high": return "bg-red-500/20 text-red-400";
    default: return "bg-gray-500/20 text-gray-400";
  }
}

export function exportToCSV(data: Record<string, unknown>[], filename: string) {
  if (!data.length) return;
  const headers = Object.keys(data[0]);
  const rows = data.map((row) =>
    headers.map((h) => {
      const val = row[h];
      const str = val == null ? "" : String(val);
      return str.includes(",") || str.includes('"') || str.includes("\n")
        ? `"${str.replace(/"/g, '""')}"`
        : str;
    }).join(",")
  );
  const csv = "\uFEFF" + [headers.join(","), ...rows].join("\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}
