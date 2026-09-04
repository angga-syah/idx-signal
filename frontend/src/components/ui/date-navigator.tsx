"use client";

import { ChevronLeft, ChevronRight, Calendar } from "lucide-react";
import { cn } from "@/lib/utils";

interface DateNavigatorProps {
  currentDate: string;
  dates: string[]; // sorted desc
  onDateChange: (date: string) => void;
  label?: string;
}

export function DateNavigator({ currentDate, dates, onDateChange, label }: DateNavigatorProps) {
  const currentIdx = dates.indexOf(currentDate);

  const goNext = () => {
    // Next = more recent = lower index
    if (currentIdx > 0) {
      onDateChange(dates[currentIdx - 1]);
    }
  };

  const goPrev = () => {
    // Prev = older = higher index
    if (currentIdx < dates.length - 1) {
      onDateChange(dates[currentIdx + 1]);
    }
  };

  const hasPrev = currentIdx < dates.length - 1;
  const hasNext = currentIdx > 0;

  // Format date for display
  const displayDate = currentDate
    ? new Date(currentDate + "T00:00:00").toLocaleDateString("en-GB", {
        weekday: "short",
        day: "numeric",
        month: "short",
        year: "numeric",
      })
    : "No date";

  return (
    <div className="flex items-center gap-1.5 md:gap-2 flex-wrap">
      {label && <span className="text-sm text-[var(--muted-foreground)] mr-1">{label}</span>}
      <button
        onClick={goPrev}
        disabled={!hasPrev}
        className={cn(
          "p-1.5 rounded-lg border border-[var(--border)] transition-colors",
          hasPrev ? "hover:bg-[var(--muted)] text-[var(--foreground)]" : "opacity-30 cursor-not-allowed"
        )}
        title="Previous day"
      >
        <ChevronLeft size={16} />
      </button>

      <div className="flex items-center gap-1.5 px-2 md:px-3 py-1.5 rounded-lg bg-[var(--card)] border border-[var(--border)] justify-center">
        <Calendar size={14} className="text-[var(--muted-foreground)] hidden sm:block" />
        <span className="text-xs md:text-sm font-medium">{displayDate}</span>
      </div>

      <button
        onClick={goNext}
        disabled={!hasNext}
        className={cn(
          "p-1.5 rounded-lg border border-[var(--border)] transition-colors",
          hasNext ? "hover:bg-[var(--muted)] text-[var(--foreground)]" : "opacity-30 cursor-not-allowed"
        )}
        title="Next day"
      >
        <ChevronRight size={16} />
      </button>

      {/* Quick date picker */}
      <input
        type="date"
        value={currentDate}
        onChange={(e) => {
          const val = e.target.value;
          // Snap to nearest available date
          if (dates.includes(val)) {
            onDateChange(val);
          } else {
            // Find closest date
            const closest = dates.find((d) => d <= val);
            if (closest) onDateChange(closest);
          }
        }}
        className="px-2 py-1.5 bg-[var(--card)] border border-[var(--border)] rounded-lg text-xs md:text-sm w-[120px] md:w-[130px]"
      />
    </div>
  );
}
