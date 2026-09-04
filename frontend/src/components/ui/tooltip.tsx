"use client";

import { useState, useRef, useEffect, useCallback } from "react";
import { createPortal } from "react-dom";

interface TooltipProps {
  text: string;
  children?: React.ReactNode;
}

/**
 * Tooltip that renders via portal (fixed position) so it never gets
 * clipped by overflow:auto/hidden containers like scrollable tables.
 */
export function Tooltip({ text, children }: TooltipProps) {
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState({ top: 0, left: 0, below: false });
  const triggerRef = useRef<HTMLSpanElement>(null);
  const [mounted, setMounted] = useState(false);

  useEffect(() => { setMounted(true); }, []);

  const calcPos = useCallback(() => {
    if (!triggerRef.current) return;
    const r = triggerRef.current.getBoundingClientRect();
    const tooltipH = 120; // rough estimate
    const spaceAbove = r.top;
    const below = spaceAbove < tooltipH + 8;
    setPos({
      top: below ? r.bottom + 6 : r.top - 6,
      left: Math.min(r.left, window.innerWidth - 250),
      below,
    });
  }, []);

  const show = useCallback(() => { calcPos(); setOpen(true); }, [calcPos]);
  const hide = useCallback(() => setOpen(false), []);

  // Close on outside click (mobile)
  useEffect(() => {
    if (!open) return;
    const handler = (e: MouseEvent) => {
      if (triggerRef.current && !triggerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, [open]);

  const popup = open && mounted ? createPortal(
    <div
      style={{
        position: "fixed",
        top: pos.below ? pos.top : undefined,
        bottom: pos.below ? undefined : window.innerHeight - pos.top,
        left: pos.left,
        zIndex: 9999,
      }}
      className="w-64 bg-zinc-900 border border-zinc-700 rounded-lg p-2.5 text-xs text-zinc-200 leading-relaxed shadow-2xl pointer-events-none whitespace-pre-line"
    >
      {text}
    </div>,
    document.body,
  ) : null;

  return (
    <span className="inline-flex items-center gap-1">
      {children}
      <span
        ref={triggerRef}
        className="cursor-help text-[var(--muted-foreground)] opacity-50 hover:opacity-100 text-[10px] leading-none select-none inline-flex items-center justify-center w-3.5 h-3.5 rounded-full border border-current shrink-0"
        onMouseEnter={show}
        onMouseLeave={hide}
        onClick={(e) => { e.stopPropagation(); open ? hide() : show(); }}
        aria-label="info"
      >
        ?
      </span>
      {popup}
    </span>
  );
}
