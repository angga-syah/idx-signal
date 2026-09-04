"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { api, Stock, Sector, PaginatedResponse } from "@/lib/api";
import { formatMarketCap, cn } from "@/lib/utils";
import { Search, ChevronUp, ChevronDown, Plus, X } from "lucide-react";

type SortKey = "ticker" | "name" | "sector_name" | "board" | "market_cap";

export default function StocksPage() {
  const [stocks, setStocks] = useState<PaginatedResponse<Stock> | null>(null);
  const [sectors, setSectors] = useState<Sector[]>([]);
  const [search, setSearch] = useState("");
  const [sectorId, setSectorId] = useState("");
  const [sortBy, setSortBy] = useState<SortKey>("ticker");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const perPage = 40;

  // Add Stock modal state
  const [showModal, setShowModal] = useState(false);
  const [newTicker, setNewTicker] = useState("");
  const [newName, setNewName] = useState("");
  const [newSectorId, setNewSectorId] = useState("");
  const [newBoard, setNewBoard] = useState("Pengembangan");
  const [adding, setAdding] = useState(false);
  const [addError, setAddError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [data, secs] = await Promise.all([
        api.getStocks({
          search: search || undefined,
          sector_id: sectorId ? Number(sectorId) : undefined,
          sort_by: sortBy,
          sort_dir: sortDir,
          page,
          per_page: perPage,
        }),
        sectors.length ? Promise.resolve(sectors) : api.getSectors(),
      ]);
      setStocks(data);
      if (!sectors.length) setSectors(secs as Sector[]);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  }, [search, sectorId, sortBy, sortDir, page, sectors.length]);

  useEffect(() => { load(); }, [load]);

  const handleSort = (key: SortKey) => {
    if (sortBy === key) {
      setSortDir(sortDir === "asc" ? "desc" : "asc");
    } else {
      setSortBy(key);
      setSortDir(key === "market_cap" ? "desc" : "asc");
    }
    setPage(1);
  };

  const SortIcon = ({ col }: { col: SortKey }) => {
    if (sortBy !== col) return <ChevronUp size={12} className="opacity-20" />;
    return sortDir === "asc"
      ? <ChevronUp size={12} className="text-[var(--accent-foreground)]" />
      : <ChevronDown size={12} className="text-[var(--accent-foreground)]" />;
  };

  const handleAddStock = async () => {
    if (!newTicker || !newName || !newSectorId) {
      setAddError("Ticker, Name, dan Sector wajib diisi.");
      return;
    }
    setAdding(true);
    setAddError("");
    try {
      await api.createStock({
        ticker: newTicker,
        name: newName,
        sector_id: Number(newSectorId),
        board: newBoard,
      });
      setShowModal(false);
      setNewTicker(""); setNewName(""); setNewSectorId(""); setNewBoard("Pengembangan");
      load();
    } catch (e: any) {
      setAddError(e.message ?? "Gagal menambahkan saham.");
    } finally {
      setAdding(false);
    }
  };

  // Split items into two columns
  const items = stocks?.items ?? [];
  const half = Math.ceil(items.length / 2);
  const leftCol = items.slice(0, half);
  const rightCol = items.slice(half);
  const startNum = (page - 1) * perPage;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl md:text-2xl font-bold">Stock Browser</h1>
        <button
          onClick={() => { setShowModal(true); setAddError(""); }}
          className="hidden md:flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[var(--accent)] text-[var(--accent-foreground)] text-sm font-medium hover:opacity-90"
        >
          <Plus size={15} /> Add Stock
        </button>
      </div>

      <div className="flex items-center gap-2 md:gap-3 flex-wrap">
        <div className="relative flex-1 min-w-[150px] max-w-sm">
          <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--muted-foreground)]" />
          <input
            type="text"
            placeholder="Search ticker or name..."
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            className="w-full pl-9 pr-3 py-2 bg-[var(--card)] border border-[var(--border)] rounded-lg text-sm"
          />
        </div>
        <select value={sectorId} onChange={(e) => { setSectorId(e.target.value); setPage(1); }} className="px-2 md:px-3 py-2 bg-[var(--card)] border border-[var(--border)] rounded-lg text-xs md:text-sm">
          <option value="">All Sectors</option>
          {sectors.map((s) => <option key={s.id} value={s.id}>{s.name} ({s.stock_count})</option>)}
        </select>

        {/* Sort buttons */}
        <div className="flex items-center gap-1 text-xs text-[var(--muted-foreground)]">
          <span className="hidden sm:inline">Sort:</span>
          {(["ticker", "name", "market_cap"] as SortKey[]).map((key) => (
            <button
              key={key}
              onClick={() => handleSort(key)}
              className={cn(
                "px-2 py-1 rounded border text-xs",
                sortBy === key
                  ? "bg-[var(--accent)] text-[var(--accent-foreground)] border-transparent"
                  : "border-[var(--border)] bg-[var(--card)] hover:bg-[var(--muted)]"
              )}
            >
              <span className="flex items-center gap-0.5">
                {key === "ticker" ? "Ticker" : key === "name" ? "Name" : "MCap"}
                {sortBy === key && <SortIcon col={key} />}
              </span>
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <div className="text-center py-12 text-[var(--muted-foreground)]">Loading...</div>
      ) : (
        <>
          <div className="text-sm text-[var(--muted-foreground)]">{stocks?.total ?? 0} stocks found</div>

          {/* Two-column grid layout */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
            {[leftCol, rightCol].map((col, colIdx) => (
              <div key={colIdx} className="bg-[var(--card)] rounded-xl border border-[var(--border)] overflow-hidden">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-[var(--border)] text-[var(--muted-foreground)] text-xs">
                      <th className="p-2 text-left w-8">#</th>
                      <th className="p-2 text-left">Ticker</th>
                      <th className="p-2 text-left">Name</th>
                      <th className="p-2 text-left hidden md:table-cell">Sector</th>
                      <th className="p-2 text-right hidden sm:table-cell">MCap</th>
                    </tr>
                  </thead>
                  <tbody>
                    {col.map((s, i) => {
                      const num = startNum + (colIdx === 0 ? i : half + i) + 1;
                      return (
                        <tr key={s.id} className="border-b border-[var(--border)] hover:bg-[var(--muted)]">
                          <td className="p-2 text-xs text-[var(--muted-foreground)]">{num}</td>
                          <td className="p-2">
                            <Link href={`/chart/${s.ticker}`} className="text-[var(--accent-foreground)] hover:underline font-medium text-xs md:text-sm">
                              {s.ticker}
                            </Link>
                          </td>
                          <td className="p-2 max-w-[120px] md:max-w-[180px] truncate text-xs">{s.name}</td>
                          <td className="p-2 text-xs text-[var(--muted-foreground)] hidden md:table-cell">{s.sector_name}</td>
                          <td className="p-2 text-right text-xs hidden sm:table-cell">
                            {s.shares_outstanding && s.last_close
                              ? formatMarketCap(s.shares_outstanding * s.last_close)
                              : "-"}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ))}
          </div>

          {stocks && stocks.pages > 1 && (
            <div className="flex items-center justify-center gap-2">
              <button disabled={page <= 1} onClick={() => setPage(page - 1)} className="px-3 py-1.5 rounded bg-[var(--card)] border border-[var(--border)] text-sm disabled:opacity-30">Prev</button>
              <span className="text-sm text-[var(--muted-foreground)]">Page {page} of {stocks.pages}</span>
              <button disabled={page >= stocks.pages} onClick={() => setPage(page + 1)} className="px-3 py-1.5 rounded bg-[var(--card)] border border-[var(--border)] text-sm disabled:opacity-30">Next</button>
            </div>
          )}
        </>
      )}
      {/* Add Stock Modal */}
      {showModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60">
          <div className="bg-[var(--card)] border border-[var(--border)] rounded-xl p-6 w-full max-w-md space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold">Add New Stock</h2>
              <button onClick={() => setShowModal(false)} className="p-1 rounded hover:bg-[var(--muted)]"><X size={18} /></button>
            </div>
            <div className="space-y-3">
              <div>
                <label className="text-xs text-[var(--muted-foreground)] mb-1 block">Ticker *</label>
                <input
                  type="text" placeholder="e.g. BBCA" value={newTicker}
                  onChange={(e) => setNewTicker(e.target.value.toUpperCase())}
                  className="w-full px-3 py-2 bg-[var(--background)] border border-[var(--border)] rounded-lg text-sm"
                />
              </div>
              <div>
                <label className="text-xs text-[var(--muted-foreground)] mb-1 block">Company Name *</label>
                <input
                  type="text" placeholder="e.g. PT Bank Central Asia Tbk" value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  className="w-full px-3 py-2 bg-[var(--background)] border border-[var(--border)] rounded-lg text-sm"
                />
              </div>
              <div>
                <label className="text-xs text-[var(--muted-foreground)] mb-1 block">Sector *</label>
                <select
                  value={newSectorId} onChange={(e) => setNewSectorId(e.target.value)}
                  className="w-full px-3 py-2 bg-[var(--background)] border border-[var(--border)] rounded-lg text-sm"
                >
                  <option value="">Select sector...</option>
                  {sectors.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                </select>
              </div>
              <div>
                <label className="text-xs text-[var(--muted-foreground)] mb-1 block">Board</label>
                <select
                  value={newBoard} onChange={(e) => setNewBoard(e.target.value)}
                  className="w-full px-3 py-2 bg-[var(--background)] border border-[var(--border)] rounded-lg text-sm"
                >
                  <option value="Utama">Utama</option>
                  <option value="Pengembangan">Pengembangan</option>
                  <option value="Akselerasi">Akselerasi</option>
                </select>
              </div>
              {addError && <p className="text-xs text-red-400">{addError}</p>}
            </div>
            <div className="flex gap-2 justify-end">
              <button onClick={() => setShowModal(false)} className="px-4 py-2 rounded-lg border border-[var(--border)] text-sm hover:bg-[var(--muted)]">Cancel</button>
              <button onClick={handleAddStock} disabled={adding} className="px-4 py-2 rounded-lg bg-[var(--accent)] text-[var(--accent-foreground)] text-sm font-medium disabled:opacity-50">
                {adding ? "Adding..." : "Add Stock"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
