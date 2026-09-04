/**
 * Shared smart recommendation logic for buy signal tracking.
 * Used by signals/page.tsx and signals/[ticker]/page.tsx.
 */

export interface TrackingEntryLike {
  tracking_day: number;
  is_filled: boolean;
  close_price?: number | null;
  price_change_pct?: number | null;
  high_since_signal?: number | null;
}

export interface SignalLike {
  entry_price: number;
  stop_loss: number;
  target_1: number;
  target_2?: number | null;
}

export interface MarketConditionLike {
  condition_id: string;
}

function fmt(n: number) {
  return n.toLocaleString("id-ID");
}

export function getSmartRec(
  t: TrackingEntryLike,
  signal: SignalLike,
  mc: MarketConditionLike | null,
  prevT: TrackingEntryLike | null,
  prevPrevT: TrackingEntryLike | null = null,
): { text: string; color: string } {
  if (!t.is_filled || t.close_price == null) {
    return { text: "PENDING", color: "text-[var(--muted-foreground)]" };
  }

  const close = t.close_price;
  const { entry_price: entry, stop_loss: sl, target_1: tp1, target_2: tp2 } = signal;
  const changePct = t.price_change_pct ?? ((close - entry) / entry * 100);
  const tp1Pct = (tp1 - entry) / entry * 100;
  const slPct = (entry - sl) / entry * 100;

  const high = t.high_since_signal ?? close;
  const pullbackPct = high > 0 ? (close - high) / high * 100 : 0;
  const stillNearHigh = pullbackPct > -3;
  const maxGainPct = (high - entry) / entry * 100;

  // Momentum: compare close vs previous tracking days
  const prevClose = prevT?.is_filled && prevT.close_price != null ? prevT.close_price : null;
  const prevPrevClose = prevPrevT?.is_filled && prevPrevT.close_price != null ? prevPrevT.close_price : null;

  const recovering = prevClose != null ? close > prevClose : null;

  // Momentum trend: 3-point direction
  // +2 = both up, +1 = mixed up, 0 = flat/mixed, -1 = mixed down, -2 = both down
  let momentumScore = 0;
  if (prevClose != null) momentumScore += close > prevClose ? 1 : close < prevClose ? -1 : 0;
  if (prevPrevClose != null && prevClose != null) momentumScore += prevClose > prevPrevClose ? 1 : prevClose < prevPrevClose ? -1 : 0;

  const cond = mc?.condition_id ?? "sideways";
  const isBull = cond === "bull";
  const isBear = cond === "bear";

  // ── Past TP2 ──────────────────────────────────────────────────────────────
  if (tp2 && close >= tp2) {
    return stillNearHigh
      ? { text: "TP2 tercapai — HOLD jika masih naik kuat", color: "text-green-400" }
      : { text: `TP2 tercapai, koreksi ${Math.abs(pullbackPct).toFixed(0)}% dari puncak — pertimbangkan jual`, color: "text-yellow-400" };
  }

  // ── At or above TP1 ───────────────────────────────────────────────────────
  if (close >= tp1) {
    if (stillNearHigh) {
      if (isBull) return { text: "TP1 tercapai — HOLD, market kuat, biarkan ke TP2", color: "text-green-400" };
      if (isBear) return { text: "TP1 tercapai — ambil profit, market sedang koreksi", color: "text-yellow-400" };
      return { text: "TP1 tercapai — HOLD jika masih naik, siap-siap TP2", color: "text-green-400" };
    }
    const pb = Math.abs(pullbackPct).toFixed(0);
    if (pullbackPct < -8) return { text: `TP1 tercapai lalu koreksi ${pb}% dari puncak — pertimbangkan jual`, color: "text-orange-400" };
    return { text: `TP1 tercapai, mulai koreksi ${pb}% — pantau, siap ambil profit`, color: "text-yellow-400" };
  }

  // ── Sempat sentuh TP1 tapi sekarang di bawahnya ───────────────────────────
  if (maxGainPct >= tp1Pct && close < tp1) {
    const pb = Math.abs(pullbackPct).toFixed(0);
    return {
      text: `Sempat sentuh TP1, lalu turun ${pb}% — pertimbangkan keluar jika tidak recovery`,
      color: "text-orange-400",
    };
  }

  // ── Mendekati TP1 (≥80%) ──────────────────────────────────────────────────
  if (changePct >= tp1Pct * 0.8 && changePct > 0) {
    return isBear
      ? { text: `Mendekati TP1 (${fmt(tp1)}) — market koreksi, siap-siap ambil profit`, color: "text-yellow-400" }
      : { text: `Mendekati TP1 (${fmt(tp1)}) — HOLD, pantau saat menyentuh target`, color: "text-green-300" };
  }

  // ── Positif: tambah konteks momentum ─────────────────────────────────────
  if (changePct > 0) {
    if (momentumScore >= 2) {
      return { text: `HOLD — momentum kuat, naik konsisten (+${changePct.toFixed(1)}%)`, color: "text-green-400" };
    }
    if (momentumScore <= -1 && prevClose != null) {
      const prevChangePct = ((prevClose - entry) / entry * 100);
      return {
        text: `HOLD — tapi mulai melemah dari +${prevChangePct.toFixed(1)}% ke +${changePct.toFixed(1)}%, pantau`,
        color: "text-yellow-300",
      };
    }
    if (isBear) {
      return { text: `HOLD — on track +${changePct.toFixed(1)}%, waspada market koreksi`, color: "text-yellow-300" };
    }
    return { text: `HOLD — on track +${changePct.toFixed(1)}%`, color: "text-green-300" };
  }

  // ── Flat (0%) ─────────────────────────────────────────────────────────────
  if (changePct === 0 && prevClose == null) {
    return isBear
      ? { text: `WATCH — market koreksi, pantau SL (${fmt(sl)})`, color: "text-yellow-400" }
      : { text: `HOLD — flat di entry, pantau SL (${fmt(sl)})`, color: "text-yellow-300" };
  }

  // ── Di bawah atau di SL ───────────────────────────────────────────────────
  if (close <= sl || changePct <= -slPct) {
    if (recovering === true && !isBear) {
      return { text: "Di bawah SL tapi ada recovery — HOLD, pantau besok", color: "text-yellow-400" };
    }
    if (isBear) return { text: "SL tembus & market lemah — pertimbangkan CUT LOSS", color: "text-red-400" };
    return { text: "SL tembus — evaluasi, pertimbangkan cut jika tidak recovery", color: "text-orange-400" };
  }

  // ── Negatif tapi di atas SL ───────────────────────────────────────────────
  if (momentumScore >= 1 && recovering === true) {
    return { text: `HOLD — koreksi wajar, ada pemulihan (${changePct.toFixed(1)}%)`, color: "text-yellow-300" };
  }
  if (momentumScore <= -2) {
    return { text: `WATCH — melemah konsisten (${changePct.toFixed(1)}%), pantau SL (${fmt(sl)})`, color: "text-orange-400" };
  }
  if (isBear) {
    return { text: `WATCH — market koreksi, pantau SL (${fmt(sl)})`, color: "text-yellow-400" };
  }
  return { text: `HOLD — dalam toleransi (${changePct.toFixed(1)}%), SL di ${fmt(sl)}`, color: "text-yellow-300" };
}
