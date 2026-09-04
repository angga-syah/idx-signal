"use client";

import { useState, useEffect, useRef, useCallback } from "react";
import { createPortal } from "react-dom";
import { useRouter } from "next/navigation";
import { Search, X, TrendingUp, LineChart } from "lucide-react";
import { api, Stock } from "@/lib/api";
import { cn } from "@/lib/utils";

interface GlobalSearchProps {
  collapsed?: boolean;
}

export function GlobalSearch({ collapsed }: GlobalSearchProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Stock[]>([]);
  const [loading, setLoading] = useState(false);
  const [selected, setSelected] = useState(0);
  const [mounted, setMounted] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const router = useRouter();

  useEffect(() => { setMounted(true); }, []);

  // Keyboard shortcut Ctrl+K / Cmd+K
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "k") {
        e.preventDefault();
        setOpen(true);
      }
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);

  // Focus input when modal opens
  useEffect(() => {
    if (open) {
      setQuery("");
      setResults([]);
      setSelected(0);
      setTimeout(() => inputRef.current?.focus(), 50);
    }
  }, [open]);

  // Debounced search
  useEffect(() => {
    if (!query.trim()) { setResults([]); return; }
    const timer = setTimeout(async () => {
      setLoading(true);
      try {
        const res = await api.getStocks({ search: query.trim(), per_page: 10 });
        setResults(res.items);
        setSelected(0);
      } catch { setResults([]); }
      finally { setLoading(false); }
    }, 250);
    return () => clearTimeout(timer);
  }, [query]);

  const navigate = useCallback((ticker: string) => {
    router.push(`/chart/${ticker}`);
    setOpen(false);
  }, [router]);

  const handleKey = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setSelected((s) => Math.min(s + 1, results.length - 1)); }
    if (e.key === "ArrowUp") { e.preventDefault(); setSelected((s) => Math.max(s - 1, 0)); }
    if (e.key === "Enter" && results[selected]) navigate(results[selected].ticker);
  };

  return (
    <>
      {/* Trigger button in sidebar */}
      <button
        onClick={() => setOpen(true)}
        title="Search stocks (Ctrl+K)"
        className={cn(
          "flex items-center gap-2 rounded-lg border border-[var(--border)] bg-[var(--background)] text-[var(--muted-foreground)] hover:text-[var(--foreground)] hover:border-[var(--muted-foreground)]/40 transition-colors",
          collapsed
            ? "w-9 h-9 justify-center mx-auto"
            : "w-full px-3 py-2 text-sm"
        )}
      >
        <Search size={15} className="shrink-0" />
        {!collapsed && (
          <>
            <span className="flex-1 text-left text-xs">Cari saham...</span>
            <kbd className="hidden sm:inline text-[10px] bg-[var(--muted)] px-1 py-0.5 rounded border border-[var(--border)]">⌃K</kbd>
          </>
        )}
      </button>

      {/* Modal overlay — rendered via portal to escape chart canvas GPU compositing layers */}
      {open && mounted && createPortal(
        <div
          className="flex items-start justify-center pt-[10vh] px-4 bg-black/60"
          style={{ position: "fixed", inset: 0, zIndex: 2147483647, transform: "translateZ(0)" }}
          onClick={() => setOpen(false)}
        >
          <div
            className="w-full max-w-lg bg-[var(--card)] border border-[var(--border)] rounded-xl shadow-2xl shadow-black/50 overflow-hidden"
            style={{ position: "relative", zIndex: 2147483647, transform: "translateZ(0)" }}
            onClick={(e) => e.stopPropagation()}
          >
            {/* Search input */}
            <div className="flex items-center gap-3 px-4 py-3 border-b border-[var(--border)]">
              <Search size={18} className="text-[var(--muted-foreground)] shrink-0" />
              <input
                ref={inputRef}
                type="text"
                placeholder="Cari ticker atau nama saham..."
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={handleKey}
                className="flex-1 bg-transparent text-sm outline-none placeholder:text-[var(--muted-foreground)]"
              />
              {query && (
                <button onClick={() => setQuery("")} className="text-[var(--muted-foreground)] hover:text-[var(--foreground)]">
                  <X size={15} />
                </button>
              )}
              <button onClick={() => setOpen(false)} className="text-[var(--muted-foreground)] hover:text-[var(--foreground)] ml-1">
                <kbd className="text-[10px] bg-[var(--muted)] px-1.5 py-0.5 rounded border border-[var(--border)]">ESC</kbd>
              </button>
            </div>

            {/* Results */}
            <div className="max-h-80 overflow-y-auto">
              {loading && (
                <div className="px-4 py-6 text-center text-sm text-[var(--muted-foreground)]">Mencari...</div>
              )}
              {!loading && query && results.length === 0 && (
                <div className="px-4 py-6 text-center text-sm text-[var(--muted-foreground)]">Tidak ditemukan: <span className="text-[var(--foreground)]">{query}</span></div>
              )}
              {!loading && results.map((stock, i) => (
                <button
                  key={stock.id}
                  onClick={() => navigate(stock.ticker)}
                  onMouseEnter={() => setSelected(i)}
                  className={cn(
                    "w-full flex items-center gap-3 px-4 py-2.5 text-left transition-colors",
                    i === selected ? "bg-[var(--accent)]/20" : "hover:bg-[var(--muted)]/50"
                  )}
                >
                  <div className={cn(
                    "w-8 h-8 rounded-md flex items-center justify-center shrink-0 text-[10px] font-bold",
                    i === selected ? "bg-[var(--accent)] text-[var(--accent-foreground)]" : "bg-[var(--muted)] text-[var(--muted-foreground)]"
                  )}>
                    {stock.ticker.slice(0, 2)}
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-sm">{stock.ticker}</span>
                      {stock.board && (
                        <span className="text-[10px] px-1 py-0.5 rounded bg-[var(--muted)] text-[var(--muted-foreground)]">{stock.board}</span>
                      )}
                    </div>
                    <p className="text-xs text-[var(--muted-foreground)] truncate">{stock.name}</p>
                  </div>
                  <div className="text-right shrink-0">
                    <p className="text-xs text-[var(--muted-foreground)]">{stock.sector_name}</p>
                    <div className="flex items-center gap-1 justify-end mt-0.5">
                      <LineChart size={10} className="text-[var(--muted-foreground)]" />
                      <span className="text-[10px] text-[var(--muted-foreground)]">chart</span>
                    </div>
                  </div>
                </button>
              ))}
              {!query && (
                <div className="px-4 py-5 text-center text-xs text-[var(--muted-foreground)]">
                  Ketik ticker (mis. BBCA) atau nama perusahaan
                  <div className="mt-2 flex items-center justify-center gap-4 text-[10px]">
                    <span><kbd className="bg-[var(--muted)] px-1 rounded border border-[var(--border)]">↑↓</kbd> navigasi</span>
                    <span><kbd className="bg-[var(--muted)] px-1 rounded border border-[var(--border)]">Enter</kbd> buka chart</span>
                    <span><kbd className="bg-[var(--muted)] px-1 rounded border border-[var(--border)]">Esc</kbd> tutup</span>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>,
        document.body
      )}
    </>
  );
}
