"""Pre-pump signal engine.

Philosophy:
  The biggest edge in IDX small/mid-caps is to enter BEFORE the price moves —
  specifically during steps 1-2 of the bandar cycle (accumulation / quiet buying)
  before step 3 (mark-up / distribution).

  This engine scans for that accumulation fingerprint using two data sources:
    A. Foreign flow streak from IDX (available every day, free)
    B. Stockbit BandarDetector + per-stock broker data (rich, per-broker granularity)

  When either (or both) signals are present AND the price is still flat (not yet
  broken out), we have a high-probability pre-breakout setup.

Scoring (max 100):
  ── Smart Money (max 65) ──────────────────────────────────────────────────
  Asing streak 5+d          : 35 pts   (the strongest foreign buying signal)
  Asing streak 3-4d         : 25 pts
  Asing streak 1-2d         : 10 pts
  Stockbit "Strong Acc"     : 25 pts   (stacks with Asing streak, max 65 total)
  Stockbit "Acc"            : 15 pts
  Stockbit broker buyers > 5: +5 pts

  ── Price Behaviour (max 30) ─────────────────────────────────────────────
  Price range 5d < 2%       : 20 pts   (very tight = pre-breakout coil)
  Price range 5d 2-4%       : 12 pts
  Price range 5d 4-6%       : 5  pts
  Volume rising today vs 7d : 10 pts   (accumulation volume expanding)

  ── Structural (max 10) ──────────────────────────────────────────────────
  Above MA20                : 8  pts   (uptrend context)
  Low ATR (<2%)             : 2  pts   (coiling volatility)

Fire condition : total_score >= 40 AND (asing_streak >= 3 OR stockbit_score >= 15)
Hard block     : Stockbit "Dist" / "Strong Dist" → skip immediately
"""
import logging
from datetime import date, timedelta
from typing import Optional

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.models.stock import Stock
from app.models.price import DailyPrice
from app.models.prepump_signal import PrepumpSignal
from app.services.signal_engine import load_prices_as_df
from app.services.technical import calculate_all_indicators

logger = logging.getLogger(__name__)

PREPUMP_SCORE_THRESHOLD = 40
PREPUMP_MIN_ASING_OR_STOCKBIT = True   # must have asing >= 3 OR stockbit >= 15


# ---------------------------------------------------------------------------
# Asing streak scorer
# ---------------------------------------------------------------------------

def _score_asing_streak(db: Session, stock_id: int, as_of_date: date) -> tuple[int, int, float]:
    """Count consecutive days of net foreign buy from foreign_flows table.

    Returns (score, streak_days, latest_net_value_IDR).
    Checks up to 10 most recent rows.
    """
    from app.models.foreign_flow import ForeignFlow

    rows = (
        db.query(ForeignFlow)
        .filter(
            ForeignFlow.stock_id == stock_id,
            ForeignFlow.date <= as_of_date,
        )
        .order_by(ForeignFlow.date.desc())
        .limit(10)
        .all()
    )
    if not rows:
        return 0, 0, 0.0

    # Count consecutive net-buy days (most-recent first)
    streak = 0
    for r in rows:
        if r.net_foreign is not None and r.net_foreign > 0:
            streak += 1
        else:
            break

    latest_net_val = float(rows[0].value or 0) if rows[0].net_foreign and rows[0].net_foreign > 0 else 0.0

    if streak >= 5:
        score = 35
    elif streak >= 3:
        score = 25
    elif streak >= 1:
        score = 10
    else:
        score = 0

    return score, streak, latest_net_val


# ---------------------------------------------------------------------------
# Stockbit scorer (wraps existing scorer, extracts accdist label)
# ---------------------------------------------------------------------------

def _score_stockbit(db: Session, stock_id: int, ticker: str, as_of_date: date) -> tuple[int, str, int]:
    """Return (stockbit_score, accdist_label, number_broker_buysell).

    Uses the existing score_broker_accumulation_stockbit() from stockbit_fetcher,
    plus fetches the raw BandarDetector row for the labels we need.
    """
    stockbit_score = 0
    accdist = ""
    nbbs = 0

    try:
        from app.services.stockbit_fetcher import score_broker_accumulation_stockbit
        stockbit_score, _reason = score_broker_accumulation_stockbit(
            db, stock_id, ticker, as_of_date
        )
    except Exception as exc:
        logger.debug("Stockbit scorer error for %s: %s", ticker, exc)

    try:
        from app.models.bandar_detector import BandarDetector
        bd = (
            db.query(BandarDetector)
            .filter(
                BandarDetector.stock_id == stock_id,
                BandarDetector.date <= as_of_date,
            )
            .order_by(BandarDetector.date.desc())
            .first()
        )
        if bd and (as_of_date - bd.date).days <= 5:
            accdist = bd.accdist or ""
            nbbs    = bd.number_broker_buysell or 0
    except Exception as exc:
        logger.debug("BandarDetector fetch error for %s: %s", ticker, exc)

    return stockbit_score, accdist, nbbs


# ---------------------------------------------------------------------------
# Price behaviour scorer
# ---------------------------------------------------------------------------

def _score_price_behaviour(df: pd.DataFrame) -> tuple[int, float, str, bool, float]:
    """Score how flat and coiled the price is.

    Returns (score, range_5d_pct, volume_trend, above_ma20, atr_pct).
    """
    score = 0
    latest = df.iloc[-1]
    close = float(latest["close"])

    # 5-day price range
    range_5d_pct = 0.0
    if len(df) >= 5:
        window = df.tail(5)
        hi5 = float(window["high"].max())
        lo5 = float(window["low"].min())
        if close > 0:
            range_5d_pct = (hi5 - lo5) / close * 100

    if range_5d_pct < 2:
        score += 20
    elif range_5d_pct < 4:
        score += 12
    elif range_5d_pct < 6:
        score += 5

    # Volume trend: today vs 7-day avg
    vol_trend = "flat"
    if len(df) >= 7:
        avg_vol_7 = float(df["volume"].tail(7).mean())
        today_vol = float(latest["volume"])
        if avg_vol_7 > 0:
            vol_ratio_7 = today_vol / avg_vol_7
            if vol_ratio_7 >= 1.5:
                score += 10
                vol_trend = "rising"
            elif vol_ratio_7 >= 1.2:
                score += 5
                vol_trend = "rising"
            elif vol_ratio_7 < 0.7:
                vol_trend = "falling"

    # Above MA20
    ema20 = latest.get("ema_20")
    above_ma20 = False
    if ema20 is not None and not pd.isna(ema20) and close > float(ema20):
        above_ma20 = True
        score += 8

    # Low ATR = coiling
    atr_val = latest.get("atr_14", 0)
    atr_pct = 5.0
    if atr_val and not pd.isna(atr_val) and close > 0:
        atr_pct = float(atr_val) / close * 100
    if atr_pct < 2:
        score += 2

    return score, range_5d_pct, vol_trend, above_ma20, atr_pct


# ---------------------------------------------------------------------------
# Main scanner
# ---------------------------------------------------------------------------

def generate_prepump_signals(
    db: Session,
    signal_date: date,
) -> tuple[int, int]:
    """Scan all active stocks for pre-pump (smart money accumulation) signals.

    Returns (count_saved, count_errors).
    """
    # Skip weekends / holidays
    if signal_date.weekday() >= 5:
        return 0, 0
    has_data = db.query(DailyPrice).filter(DailyPrice.date == signal_date).limit(1).first()
    if not has_data:
        logger.info("No price data for %s — skipping prepump scan", signal_date)
        return 0, 0

    stocks = db.query(Stock).filter(Stock.is_active == True).all()
    logger.info("Prepump scan: %d stocks on %s", len(stocks), signal_date)

    count = 0
    errors = 0

    for stock in stocks:
        try:
            # Skip if already generated today
            existing = (
                db.query(PrepumpSignal)
                .filter(
                    PrepumpSignal.stock_id == stock.id,
                    PrepumpSignal.signal_date == signal_date,
                )
                .first()
            )
            if existing:
                count += 1
                continue

            # ── Price data pre-check ─────────────────────────────────────
            df = load_prices_as_df(db, stock.id, limit=200, as_of_date=signal_date)
            if df.empty or len(df) < 30:
                continue

            latest = df.iloc[-1]
            close = float(latest["close"])

            # Basic liquidity filters
            if close < 50:   # skip < Rp 50
                continue
            avg_vol_20 = float(df["volume"].tail(20).mean())
            if avg_vol_20 < 100_000:
                continue
            if float(latest["volume"]) <= 0:
                continue

            # ── Smart money scoring ──────────────────────────────────────
            asing_score, asing_streak, asing_net_val = _score_asing_streak(
                db, stock.id, signal_date
            )
            stockbit_score, accdist, nbbs = _score_stockbit(
                db, stock.id, stock.ticker, signal_date
            )

            # Hard block: distribution signal kills the trade idea
            if accdist in ("Dist", "Strong Dist"):
                logger.debug("%s: prepump skipped — Stockbit Dist", stock.ticker)
                continue

            # Smart money composite (max 65)
            smart_money_score = min(asing_score + stockbit_score, 65)
            if nbbs is not None and nbbs > 5:
                smart_money_score = min(smart_money_score + 5, 65)

            # Must have at least one meaningful smart money signal
            has_asing_trigger   = asing_streak >= 3
            has_stockbit_trigger = stockbit_score >= 15
            if not (has_asing_trigger or has_stockbit_trigger):
                continue

            # ── Price behaviour scoring ──────────────────────────────────
            df = calculate_all_indicators(df)
            price_score, range_5d_pct, vol_trend, above_ma20, atr_pct = _score_price_behaviour(df)

            # Stock should NOT have already broken out (if range > 8%, it's moved)
            if range_5d_pct > 8:
                logger.debug(
                    "%s: prepump skipped — range %.1f%% too wide (already moving)",
                    stock.ticker, range_5d_pct,
                )
                continue

            total_score = smart_money_score + price_score

            if total_score < PREPUMP_SCORE_THRESHOLD:
                continue

            # ── Confidence ───────────────────────────────────────────────
            if total_score >= 70:
                confidence = "strong"
            elif total_score >= 55:
                confidence = "moderate"
            else:
                confidence = "watch"

            # ── Trade plan ───────────────────────────────────────────────
            entry_price = close
            stop_loss   = round(close * 0.93, 2)   # -7% (wider for pre-breakout hold)
            target_1    = round(close * 1.15, 2)   # +15%
            target_2    = round(close * 1.25, 2)   # +25%

            signal = PrepumpSignal(
                stock_id=stock.id,
                signal_date=signal_date,
                total_score=round(float(total_score), 1),
                confidence=confidence,
                asing_streak=asing_streak,
                asing_net_value=asing_net_val if asing_net_val else None,
                bandar_accdist=accdist or None,
                stockbit_score=float(stockbit_score) if stockbit_score else None,
                number_broker_buysell=nbbs if nbbs else None,
                price_range_5d_pct=round(range_5d_pct, 2),
                volume_trend=vol_trend,
                above_ma20=above_ma20,
                atr_pct=round(atr_pct, 2),
                entry_price=entry_price,
                stop_loss=stop_loss,
                target_1=target_1,
                target_2=target_2,
            )
            db.add(signal)
            count += 1

            logger.info(
                "Prepump signal: %s score=%.0f (asing=%dd/+%d, stockbit=%s %s)",
                stock.ticker, total_score, asing_streak, asing_score,
                accdist or "-", stockbit_score,
            )

        except Exception as exc:
            logger.error("Error in prepump scan for %s: %s", stock.ticker, exc)
            errors += 1

    db.commit()
    logger.info("Prepump scan done: %d signals, %d errors", count, errors)
    return count, errors
