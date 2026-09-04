"""Accumulation Signal Engine v2 — backtested & optimized.

Detects stocks in consolidation phase before breakout.

Backtested on IDX data Aug-Dec 2025 (20,207 signals, 104 trading days).
Key findings:
  - Duration 20+ days = D+20 WR 57.9% (most predictive factor)
  - MA Spread 3-5% BETTER than <2% (surprise — too tight = dead stock)
  - Above All MA adds ~2% WR consistently
  - Volume divergence adds ~3% WR at D+10/D+20
  - MACD+Stoch bullish slightly HURTS WR (already priced in)
  - Holding period ideal = D+20 (4 weeks)
  - Score>=55 + days>=20 = D+20 WR 59.4% (~15/day) ← sweet spot

Scoring v2 (max ~85 pts):
  - Consolidation Duration (0-20): THE most important factor
  - MA Convergence (0-15): 3-5% spread is optimal
  - Position vs MAs (0-15): above all MA = strong trend
  - Volume Profile (0-10): calm volume = ideal
  - Volatility/ATR (0-10): low ATR = consolidation
  - Volume Divergence (0-5): smart money detection
  - Indicator bonus (0-5): MACD+Stoch (reduced weight)
  - Penalty: MACD+Stoch both bullish + very tight spread = overfit penalty
"""
import logging
from datetime import date, timedelta
from typing import Optional

import numpy as np
import pandas as pd
from sqlalchemy import and_
from sqlalchemy.orm import Session

from app.models.stock import Stock
from app.models.price import DailyPrice
from app.models.signal import BuySignal
from app.models.live_signal import LiveSignalLog
from app.models.accumulation import AccumulationSignal, AccumulationTracking
from app.services.signal_engine import load_prices_as_df
from app.services.technical import calculate_all_indicators

logger = logging.getLogger(__name__)

SCORE_THRESHOLD = 45   # raised from 40 — bb_squeeze adds up to 15 pts
SPREAD_MAX_PCT = 20.0  # wider now; scoring handles filtering


# ---------------------------------------------------------------------------
# Stochastic oscillator
# ---------------------------------------------------------------------------

def _stochastic(high: pd.Series, low: pd.Series, close: pd.Series,
                k_period: int = 14, d_period: int = 3):
    lowest_low = low.rolling(window=k_period).min()
    highest_high = high.rolling(window=k_period).max()
    denom = highest_high - lowest_low
    k = 100 * (close - lowest_low) / denom.replace(0, np.nan)
    d = k.rolling(window=d_period).mean()
    return k, d


# ---------------------------------------------------------------------------
# Scoring functions (v2 — backtested)
# ---------------------------------------------------------------------------

def _score_duration(consecutive_days: int) -> int:
    """Duration is THE #1 predictor. 20+ days = D+20 WR 57.9%."""
    if consecutive_days >= 30:
        return 20  # very long consolidation
    elif consecutive_days >= 20:
        return 18
    elif consecutive_days >= 15:
        return 14
    elif consecutive_days >= 10:
        return 10
    elif consecutive_days >= 5:
        return 6
    elif consecutive_days >= 3:
        return 3
    else:
        return 0


def _score_ma_convergence(latest: pd.Series, close: float) -> tuple[int, float]:
    """MA Spread: 8-12% is optimal (backtest v6: ma_spr_8_12 in 115/200 top combos).
    Previous belief (3-5% optimal) was wrong — backtest confirms wider spread is better.
    """
    mas = []
    for p in [3, 5, 10, 20]:
        val = latest.get(f"ema_{p}")
        if val is None or pd.isna(val):
            return 0, 99.0
        mas.append(float(val))

    spread = max(mas) - min(mas)
    spread_pct = (spread / close) * 100 if close > 0 else 99.0

    if 8 <= spread_pct < 12:
        return 15, spread_pct   # optimal (ma_spr_8_12 in 115/200 top combos)
    elif 5 <= spread_pct < 8:
        return 12, spread_pct   # also good (ma_spr_5_8 in 85/200)
    elif 12 <= spread_pct < 15:
        return 10, spread_pct   # still useful
    elif 3 <= spread_pct < 5:
        return 8, spread_pct    # ok but less predictive
    elif 2 <= spread_pct < 3:
        return 5, spread_pct
    elif 1 <= spread_pct < 2:
        return 3, spread_pct
    elif spread_pct < 1:
        return 1, spread_pct    # too tight — likely dead/illiquid stock
    else:
        return 0, spread_pct    # > 15% = too diverged for accumulation


def _score_position_vs_ma(latest: pd.Series, close: float) -> tuple[int, bool]:
    """Above All MA adds ~2% WR consistently across all holding periods."""
    above = {}
    for p in [20, 50, 100, 200]:
        val = latest.get(f"ema_{p}")
        if val is not None and not pd.isna(val):
            above[p] = close > float(val)
        else:
            above[p] = False

    if not above.get(20, False):
        return 0, False

    above_all = all(above.get(p, False) for p in [20, 50, 100, 200])
    above_3 = all(above.get(p, False) for p in [20, 50, 100])
    above_2 = all(above.get(p, False) for p in [20, 50])

    if above_all:
        return 15, True
    elif above_3:
        return 10, False
    elif above_2:
        return 6, False
    else:
        return 3, False


def _score_volume(vol_ratio: float) -> int:
    """Mild volume is ideal for accumulation."""
    if pd.isna(vol_ratio) or vol_ratio <= 0:
        return 3
    if 0.5 <= vol_ratio <= 1.5:
        return 10
    elif 1.5 < vol_ratio <= 2.0:
        return 7
    elif 0.3 <= vol_ratio < 0.5:
        return 5
    elif vol_ratio < 0.3:
        return 3
    elif vol_ratio > 3:
        return 0
    else:
        return 4


def _score_atr(atr_pct: float) -> int:
    """Low ATR confirms consolidation. Backtest v6: atr_lt4_acc in 67/200 top combos.
    Previous belief (2-3% optimal) was too narrow. Any ATR < 4% is good.
    """
    if pd.isna(atr_pct) or atr_pct <= 0:
        return 3
    if 1 <= atr_pct < 4:
        return 10  # sweet spot: atr_lt4_acc covers this range
    elif atr_pct < 1:
        return 6   # very calm — possibly illiquid
    elif 4 <= atr_pct < 5:
        return 5
    elif 5 <= atr_pct < 6:
        return 2
    else:
        return 0


def _score_bb_squeeze(df: pd.DataFrame) -> tuple[int, bool]:
    """Bollinger Band squeeze: bandwidth at lowest 20% of 50-day range.

    Backtest v6: bb_squeeze in 195/200 top accumulation combos — THE most
    critical condition. Squeeze = volatility contracting = coiling before breakout.
    bb_bandwidth is already computed by calculate_all_indicators().
    """
    if len(df) < 50 or "bb_bandwidth" not in df.columns:
        return 0, False
    bw = df["bb_bandwidth"].dropna()
    if len(bw) < 50:
        return 0, False
    current_bw = float(bw.iloc[-1])
    pct_20 = float(bw.iloc[-50:].quantile(0.20))
    is_squeeze = current_bw <= pct_20
    if is_squeeze:
        return 15, True
    # Partial credit if within bottom 40%
    pct_40 = float(bw.iloc[-50:].quantile(0.40))
    if current_bw <= pct_40:
        return 5, False
    return 0, False


def _score_volume_divergence(df: pd.DataFrame) -> tuple[int, bool]:
    """Volume rising while price flat = smart money accumulating.
    Backtest: AAM + vol_div → D+10 WR 50.5%, D+20 WR 56.3%."""
    if len(df) < 10:
        return 0, False
    recent_vol = df["volume"].iloc[-5:].mean()
    prior_vol = df["volume"].iloc[-10:-5].mean()
    if prior_vol <= 0:
        return 0, False
    vol_increase = recent_vol / prior_vol
    price_change = abs(df["close"].iloc[-1] - df["close"].iloc[-5]) / df["close"].iloc[-5] * 100
    is_div = vol_increase > 1.5 and price_change < 2.0
    return (5 if is_div else 0), is_div


def _score_indicators(latest: pd.Series, prev: pd.Series) -> tuple[int, bool, bool]:
    """Reduced weight (5 pts max). Backtest showed MACD+Stoch bullish doesn't help much."""
    score = 0

    macd = latest.get("macd", 0)
    macd_sig = latest.get("macd_signal", 0)
    macd_hist = latest.get("macd_histogram", 0)
    prev_hist = prev.get("macd_histogram", 0) if prev is not None else 0

    macd_bullish = False
    if not pd.isna(macd) and not pd.isna(macd_sig):
        if macd > macd_sig:
            score += 2
            macd_bullish = True
        if not pd.isna(macd_hist) and not pd.isna(prev_hist):
            if macd_hist > prev_hist:
                score += 1

    stoch_k = latest.get("stoch_k", 50)
    stoch_d = latest.get("stoch_d", 50)
    stoch_bullish = False
    if not pd.isna(stoch_k) and not pd.isna(stoch_d):
        if stoch_k > stoch_d:
            score += 4   # period validator: stoch_bullish in #1 and #2 top acc combos
            stoch_bullish = True

    return score, macd_bullish, stoch_bullish


def _classify_confidence(score: float) -> str:
    # Max score v7: ma(15) + pos(15) + vol(10) + atr(10) + vd(5) + ind(7) + bbs(15) + duration(20) = 97
    # ind breakdown: macd(3) + stoch(4) = 7 (stoch bumped from 2→4: in period top combos #1 and #2)
    if score >= 65:
        return "strong"
    if score >= 50:
        return "moderate"
    return "watch"


# ---------------------------------------------------------------------------
# Consecutive consolidation & freshness
# ---------------------------------------------------------------------------

def count_consecutive_consolidation(
    db: Session, stock_id: int, signal_date: date, max_spread: float = SPREAD_MAX_PCT
) -> int:
    prev = (
        db.query(AccumulationSignal)
        .filter(
            AccumulationSignal.stock_id == stock_id,
            AccumulationSignal.signal_date < signal_date,
        )
        .order_by(AccumulationSignal.signal_date.desc())
        .first()
    )
    if not prev:
        return 1

    gap = (signal_date - prev.signal_date).days
    # Allow up to 7 calendar days gap to handle long weekends and public holidays
    # (normal weekend = gap 3, long weekend Lebaran etc. = up to 6-7 days)
    if gap > 7:
        return 1

    return prev.consecutive_days + 1


def check_fresh_signal(db: Session, stock_id: int, signal_date: date) -> bool:
    lookback = signal_date - timedelta(days=8)
    count = (
        db.query(AccumulationSignal)
        .filter(
            AccumulationSignal.stock_id == stock_id,
            AccumulationSignal.signal_date >= lookback,
            AccumulationSignal.signal_date < signal_date,
        )
        .count()
    )
    return count == 0


def cross_reference_signals(
    db: Session, stock_id: int, signal_date: date
) -> tuple[bool, bool]:
    also_eod = (
        db.query(BuySignal)
        .filter(BuySignal.stock_id == stock_id, BuySignal.signal_date == signal_date)
        .first()
    ) is not None

    from datetime import datetime as _dt
    day_start = _dt.combine(signal_date, _dt.min.time())
    day_end = _dt.combine(signal_date + timedelta(days=1), _dt.min.time())
    also_live = (
        db.query(LiveSignalLog)
        .filter(
            LiveSignalLog.stock_id == stock_id,
            LiveSignalLog.scanned_at >= day_start,
            LiveSignalLog.scanned_at < day_end,
            LiveSignalLog.is_new == True,
        )
        .first()
    ) is not None

    return also_eod, also_live


# ---------------------------------------------------------------------------
# Main scoring
# ---------------------------------------------------------------------------

def score_accumulation(df: pd.DataFrame) -> Optional[dict]:
    """Score a single stock for accumulation signal (v2 backtested)."""
    if len(df) < 50:
        return None

    latest = df.iloc[-1]
    prev = df.iloc[-2] if len(df) > 1 else None
    close = float(latest["close"])

    # --- Pre-filters ---
    if close < 10:
        return None

    avg_vol_20 = df["volume"].tail(20).mean()
    if avg_vol_20 < 50_000:
        return None

    if latest["volume"] <= 0:
        return None

    if len(df) >= 5:
        if df["close"].tail(5).nunique() == 1:
            return None

    # Drop > 3% today = not mild
    if prev is not None:
        daily_change = (close - float(prev["close"])) / float(prev["close"]) * 100
        if daily_change < -3:
            return None

    # --- Stochastic ---
    stoch_k, stoch_d = _stochastic(df["high"], df["low"], df["close"])
    df["stoch_k"] = stoch_k
    df["stoch_d"] = stoch_d
    latest = df.iloc[-1]
    prev = df.iloc[-2] if len(df) > 1 else None

    # --- Score (duration added later by caller) ---
    s_ma, spread_pct = _score_ma_convergence(latest, close)
    if spread_pct > SPREAD_MAX_PCT:
        return None

    s_pos, above_all = _score_position_vs_ma(latest, close)
    if s_pos == 0:
        return None  # below MA20

    vol_ratio = float(latest.get("volume_ratio", 1.0)) if not pd.isna(latest.get("volume_ratio", 1.0)) else 1.0
    s_vol = _score_volume(vol_ratio)

    atr_val = latest.get("atr_14", 0)
    atr_pct = (float(atr_val) / close * 100) if not pd.isna(atr_val) and atr_val > 0 else 5.0
    s_atr = _score_atr(atr_pct)

    s_vd, vol_div = _score_volume_divergence(df)
    s_ind, macd_bull, stoch_bull = _score_indicators(latest, prev)
    s_bbs, is_squeeze = _score_bb_squeeze(df)

    total = s_ma + s_pos + s_vol + s_atr + s_vd + s_ind + s_bbs
    # Duration added by caller (needs DB query)

    # Trade plan
    ma20 = float(latest.get("ema_20", close))
    price_to_ma20_pct = (close - ma20) / ma20 * 100 if ma20 > 0 else 0

    stop_loss = ma20 * 0.97
    target_1 = close * 1.20

    return {
        "total_score": total,
        "ma_spread_pct": round(spread_pct, 2),
        "price_to_ma20_pct": round(price_to_ma20_pct, 2),
        "above_all_ma": above_all,
        "macd_bullish": macd_bull,
        "stoch_bullish": stoch_bull,
        "indicator_score": s_ind,
        "volume_ratio": round(vol_ratio, 2),
        "atr_pct": round(atr_pct, 2),
        "volume_divergence": vol_div,
        "bb_squeeze": is_squeeze,
        "entry_price": round(close, 2),
        "stop_loss": round(stop_loss, 2),
        "target_1": round(target_1, 2),
    }


# ---------------------------------------------------------------------------
# Main generation
# ---------------------------------------------------------------------------

def generate_accumulation_signals(
    db: Session,
    signal_date: date,
) -> tuple[int, int]:
    stocks = db.query(Stock).filter(Stock.is_active == True).all()
    logger.info(f"Scanning {len(stocks)} stocks for accumulation signals on {signal_date}")

    count = 0
    errors = 0

    for stock in stocks:
        try:
            existing = db.query(AccumulationSignal).filter(
                AccumulationSignal.stock_id == stock.id,
                AccumulationSignal.signal_date == signal_date,
            ).first()
            if existing:
                count += 1
                continue

            df = load_prices_as_df(db, stock.id, limit=500, as_of_date=signal_date)
            if df.empty or len(df) < 50:
                continue

            df = calculate_all_indicators(df)
            result = score_accumulation(df)
            if result is None:
                continue

            consec = count_consecutive_consolidation(db, stock.id, signal_date)
            duration_score = _score_duration(consec)
            result["total_score"] += duration_score
            result["consecutive_days"] = consec

            # ── Stockbit BandarDetector boost ──────────────────────────────
            # When Stockbit shows institutional accumulation, boost score by
            # up to 20 pts (making smart money confirmation the deciding factor
            # when technical score is borderline).
            stockbit_score = 0
            bandar_accdist = None
            try:
                from app.services.stockbit_fetcher import score_broker_accumulation_stockbit
                stockbit_score, _sb_reason = score_broker_accumulation_stockbit(
                    db, stock.id, stock.ticker, signal_date
                )
                # Fetch accdist label for storage
                from app.models.bandar_detector import BandarDetector
                bd = (
                    db.query(BandarDetector)
                    .filter(
                        BandarDetector.stock_id == stock.id,
                        BandarDetector.date <= signal_date,
                    )
                    .order_by(BandarDetector.date.desc())
                    .first()
                )
                if bd:
                    bandar_accdist = bd.accdist
                    # Hard block: distribution signal → skip this stock
                    if bandar_accdist in ("Dist", "Strong Dist"):
                        logger.debug(
                            "%s: skipped by Stockbit distribution signal (%s)",
                            stock.ticker, bandar_accdist,
                        )
                        continue
                result["total_score"] += stockbit_score
                logger.debug(
                    "%s: Stockbit +%s pts (%s), total=%s",
                    stock.ticker, stockbit_score, bandar_accdist, result["total_score"],
                )
            except Exception as sb_exc:
                logger.debug("Stockbit scoring error for %s: %s", stock.ticker, sb_exc)

            if result["total_score"] < SCORE_THRESHOLD:
                continue

            result["is_fresh"] = check_fresh_signal(db, stock.id, signal_date)
            also_eod, also_live = cross_reference_signals(db, stock.id, signal_date)
            confidence = _classify_confidence(result["total_score"])

            signal = AccumulationSignal(
                stock_id=stock.id,
                signal_date=signal_date,
                total_score=result["total_score"],
                confidence=confidence,
                ma_spread_pct=result["ma_spread_pct"],
                price_to_ma20_pct=result["price_to_ma20_pct"],
                above_all_ma=result["above_all_ma"],
                consecutive_days=result["consecutive_days"],
                is_fresh=result["is_fresh"],
                macd_bullish=result["macd_bullish"],
                stoch_bullish=result["stoch_bullish"],
                indicator_score=result["indicator_score"],
                volume_ratio=result["volume_ratio"],
                atr_pct=result["atr_pct"],
                volume_divergence=result["volume_divergence"],
                entry_price=result["entry_price"],
                stop_loss=result["stop_loss"],
                target_1=result["target_1"],
                stockbit_score=float(stockbit_score) if stockbit_score else None,
                bandar_accdist=bandar_accdist,
                also_eod=also_eod,
                also_live=also_live,
            )
            db.add(signal)
            db.flush()  # get signal.id

            # Create tracking placeholders
            from app.services.accumulation_tracker import ACC_TRACKING_DAYS
            from app.services.signal_engine import nth_trading_day
            for day in ACC_TRACKING_DAYS:
                db.add(AccumulationTracking(
                    signal_id=signal.id,
                    tracking_day=day,
                    target_date=nth_trading_day(signal_date, day),
                ))
            count += 1

        except Exception as e:
            logger.error(f"Error scoring {stock.ticker}: {e}")
            errors += 1

    db.commit()
    logger.info(f"Accumulation scan done: {count} signals, {errors} errors")
    return count, errors
