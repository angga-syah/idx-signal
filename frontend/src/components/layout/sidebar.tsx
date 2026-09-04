"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard, TrendingUp, BarChart3, Activity,
  LineChart, ArrowUpDown, ChevronLeft, ChevronRight, Menu, X, Zap, Search,
  Globe, CalendarDays, BookOpen, Flame, Layers, GitBranch, Target,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useState, useEffect } from "react";
import { GlobalSearch } from "./global-search";

const NAV_ITEMS = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/live", label: "Live Signals", icon: Zap },
  { href: "/ara", label: "ARA Detector", icon: Target },
  { href: "/prepump", label: "Pre-pump", icon: Flame },
  { href: "/broker-flows", label: "Broker Flows", icon: GitBranch },
  { href: "/monitoring", label: "Signal Radar", icon: Layers },
  { href: "/scanner", label: "Accumulation", icon: Search },
  { href: "/signals", label: "Buy Signals", icon: TrendingUp },
  { href: "/performance", label: "Performance", icon: BarChart3 },
  { href: "/market", label: "IHSG & Breadth", icon: Globe },
  { href: "/calendar", label: "CA Calendar", icon: CalendarDays },
  { href: "/heatmap", label: "Sector Heatmap", icon: Activity },
  { href: "/movers", label: "Movers", icon: ArrowUpDown },
  { href: "/stocks", label: "Stocks & Chart", icon: LineChart },
  { href: "/fundamental", label: "Fundamental", icon: BookOpen },
];

export function Sidebar() {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  // Close mobile drawer on route change
  useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  // Prevent body scroll when drawer is open
  useEffect(() => {
    if (mobileOpen) {
      document.body.style.overflow = "hidden";
    } else {
      document.body.style.overflow = "";
    }
    return () => { document.body.style.overflow = ""; };
  }, [mobileOpen]);

  const navLinks = (
    <nav className="flex-1 p-2 space-y-1">
      {NAV_ITEMS.map((item) => {
        const isActive = pathname === item.href ||
          (item.href !== "/" && pathname.startsWith(item.href));
        const Icon = item.icon;

        return (
          <Link
            key={item.href}
            href={item.href}
            className={cn(
              "flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm transition-colors",
              isActive
                ? "bg-[var(--accent)] text-[var(--accent-foreground)] font-medium"
                : "text-[var(--muted-foreground)] hover:text-[var(--foreground)] hover:bg-[var(--muted)]"
            )}
          >
            <Icon size={18} />
            <span>{item.label}</span>
          </Link>
        );
      })}
    </nav>
  );

  return (
    <>
      {/* Mobile floating hamburger button */}
      {!mobileOpen && (
        <button
          onClick={() => setMobileOpen(true)}
          className="md:hidden fixed top-3 left-3 z-40 p-2.5 rounded-full bg-[var(--accent)] text-[var(--accent-foreground)] shadow-lg shadow-black/30"
        >
          <Menu size={20} />
        </button>
      )}

      {/* Mobile fullscreen drawer */}
      {mobileOpen && (
        <div className="md:hidden fixed inset-0 z-50 bg-[var(--background)] flex flex-col animate-slide-in">
          <div className="flex items-center justify-between p-4 border-b border-[var(--border)]">
            <h1 className="text-lg font-bold text-[var(--accent-foreground)]">IDX Signal</h1>
            <button onClick={() => setMobileOpen(false)} className="p-2 rounded-lg hover:bg-[var(--muted)]">
              <X size={20} />
            </button>
          </div>
          <div className="p-2">
            <GlobalSearch />
          </div>
          {navLinks}
          <div className="p-4 border-t border-[var(--border)] text-xs text-[var(--muted-foreground)]">
            <p>IDX Buy Signal v1.0</p>
          </div>
        </div>
      )}

      {/* Desktop sidebar */}
      <aside
        className={cn(
          "hidden md:flex h-screen sticky top-0 flex-col border-r border-[var(--border)] bg-[var(--card)] transition-all duration-200",
          collapsed ? "w-16" : "w-56"
        )}
      >
        <div className="flex items-center justify-between p-4 border-b border-[var(--border)]">
          {!collapsed && (
            <h1 className="text-lg font-bold text-[var(--accent-foreground)]">
              IDX Signal
            </h1>
          )}
          <button
            onClick={() => setCollapsed(!collapsed)}
            className="p-1 rounded hover:bg-[var(--muted)]"
          >
            {collapsed ? <ChevronRight size={18} /> : <ChevronLeft size={18} />}
          </button>
        </div>

        <div className={cn("px-2", collapsed ? "py-2" : "py-2")}>
          <GlobalSearch collapsed={collapsed} />
        </div>

        <nav className="flex-1 p-2 space-y-1">
          {NAV_ITEMS.map((item) => {
            const isActive = pathname === item.href ||
              (item.href !== "/" && pathname.startsWith(item.href));
            const Icon = item.icon;

            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm transition-colors",
                  isActive
                    ? "bg-[var(--accent)] text-[var(--accent-foreground)] font-medium"
                    : "text-[var(--muted-foreground)] hover:text-[var(--foreground)] hover:bg-[var(--muted)]"
                )}
              >
                <Icon size={18} />
                {!collapsed && <span>{item.label}</span>}
              </Link>
            );
          })}
        </nav>

        <div className="p-4 border-t border-[var(--border)] text-xs text-[var(--muted-foreground)]">
          {!collapsed && <p>IDX Buy Signal v1.0</p>}
        </div>
      </aside>
    </>
  );
}
