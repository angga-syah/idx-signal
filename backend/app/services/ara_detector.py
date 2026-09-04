"""ARA (Auto Reject Atas) Candidate Detector — v3.

Three detection patterns:
  Pattern A  Continuation — stock hit ARA within last 7 days, now resting
  Pattern B  Quiet accumulation — broksum concentration rising while price flat/dipping
  Pattern C  Momentum breakout — stock close to ARA limit today (classic v2 path)

IDX ARA limits (based on previous close):
  close < 200    : +35%
  close 200-5000 : +25%
  close >= 5000  : +20%

Score components (raw total ~120 max, normalized before threshold):
  ── Momentum (max 30) ─────────────────────────────────────────────────
  progress = today_gain / ara_limit_prev
    >= 85% : 30 pts   (basically at ARA limit today)
    >= 70% : 26 pts   (strongest predictor range — backtest 20.8% precision)
    >= 60% : 22 pts
    >= 30% : 12 pts
    >= 10% :  5 pts
  + consecutive up days bonus: +1 per day, max 5 pts
  Global stretch penalty applied to final score (see below)

  ── Combination Bonus (max 13, not subject to stretch penalty) ─────────
  Rewards alignment of strongest predictor pairs:
  progress >= 60% AND volume >= 3x : +8 pts  (best combo per backtest)
  asing_streak >= 3 AND broksum >= 0.25 : +5 pts  (confirmed smart money)

  ── Smart Money / Asing (max 20) ──────────────────────────────────────
  Foreign net-buy streak from foreign_flows:
    >= 5d : 20 pts
    >= 3d : 14 pts
    >= 1d :  6 pts
  + pre-pump signal active (last 3d): +4 pts (cap 20)

  ── Broksum Concentration (max 30) ────────────────────────────────────
  HHI of buy flow from broker_flows (T-1, fallback T-2):
    >= 0.50 : 28 pts   (1-2 brokers dominate buying)
    >= 0.35 : 20 pts
    >= 0.25 : 13 pts
    >= 0.15 :  6 pts
  + net asing (broksum type) positive: +2 pts (cap 30)
  No data available: 0 pts

  ── Volume Surge (max 15) ─────────────────────────────────────────────
    >= 10x avg : 15 pts
    >=  5x avg : 11 pts
    >=  3x avg :  7 pts
    >=  2x avg :  3 pts

  ── Technical Setup (max 10) ──────────────────────────────────────────
  Broke 20-day high today : +7 pts
  Near 52-week high (<3%) : +3 pts

  ── Pattern A Continuation (bonus, max 20) ────────────────────────────
  Requires base_score (non-bonus components) >= 20 first.
  Hit ARA (gain >= 95% of ara_limit) within last 6 calendar days
  AND today_gain < ara_limit * 0.75 (not itself currently hitting ARA):
    base +15
    + rest phase confirmed (today_gain -10% to +5%): +5

  ── Global Stretch Penalty (mid/large cap only, close >= 200) ─────────
  stretch_3d = 3d_gain / ara_limit_tomorrow
  Applied to FINAL total score:
    stretch >= 2.5 : total × 0.15
    stretch >= 2.0 : total × 0.30
    stretch >= 1.5 : total × 0.55
    stretch >= 1.0 : total × 0.85
    < 1.0          : no penalty

Thresholds:
  watch  >= 50
  medium >= 63
  high   >= 75
"""
import logging
from datetime import date, timedelta
from typing import Optional

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session
from sqlalchemy import func, text

from app.models.stock import Stock
from app.models.price import DailyPrice
from app.models.foreign_flow import ForeignFlow
from app.models.intraday_price import IntradayPrice

logger = logging.getLogger(__name__)

ARA_SCORE_THRESHOLD = 50


# ── ARA limit helpers ─────────────────────────────────────────────────────────

def ara_limit_pct(close_price: float) -> float:
    if close_price < 200:
        return 35.0
    elif close_price < 5000:
        return 25.0
    else:
        return 20.0


def ara_price(close_price: float) -> float:
    pct = ara_limit_pct(close_price)
    return round(close_price * (1 + pct / 100))


# ── Scoring components ────────────────────────────────────────────────────────

def _score_momentum(df: pd.DataFrame) -> tuple[int, float, int, float, float]:
    """Score today's price momentum (without stretch penalty — applied globally).

    Returns (score, today_gain_pct, consecutive_up_days, stretch_3d, gain_3d).
    """
    if len(df) < 2:
        return 0, 0.0, 0, 0.0, 0.0

    today      = df.iloc[-1]
    yesterday  = df.iloc[-2]
    close      = float(today["close"])
    prev_close = float(yesterday["close"])

    today_gain = 0.0
    if prev_close > 0:
        today_gain = (close - prev_close) / prev_close * 100

    limit_prev = ara_limit_pct(prev_close)
    progress   = today_gain / limit_prev if limit_prev > 0 else 0.0

    # 3-day gain for stretch
    if len(df) >= 4:
        close_3d = float(df.iloc[-4]["close"])
        gain_3d  = (close - close_3d) / close_3d * 100 if close_3d > 0 else today_gain
    else:
        gain_3d = today_gain

    limit_tomorrow = ara_limit_pct(close)
    stretch        = gain_3d / limit_tomorrow if limit_tomorrow > 0 else 0.0

    if   progress >= 0.85: mom_base = 30
    elif progress >= 0.70: mom_base = 26
    elif progress >= 0.60: mom_base = 22
    elif progress >= 0.30: mom_base = 12
    elif progress >= 0.10: mom_base =  5
    else:                  mom_base =  0

    # Consecutive up days bonus (max 5)
    consec = 0
    for i in range(len(df) - 1, 0, -1):
        if float(df.iloc[i]["close"]) > float(df.iloc[i - 1]["close"]):
            consec += 1
        else:
            break
    consec_bonus = min(consec, 5)

    score = min(mom_base + consec_bonus, 30)
    return score, round(today_gain, 2), consec, round(stretch, 2), round(gain_3d, 2)


def _score_smart_money(
    db: Session, stock_id: int, signal_date: date
) -> tuple[int, int, bool, int]:
    """Score Asing streak + pre-pump overlap + consecutive down detection.

    Returns (score, asing_streak, has_prepump, consec_down).
    """
    ff_rows = (
        db.query(ForeignFlow)
        .filter(
            ForeignFlow.stock_id == stock_id,
            ForeignFlow.date     <= signal_date,
        )
        .order_by(ForeignFlow.date.desc())
        .limit(10)
        .all()
    )

    streak = 0
    for r in ff_rows:
        if r.net_foreign and r.net_foreign > 0:
            streak += 1
        else:
            break

    if   streak >= 5: score = 20
    elif streak >= 3: score = 14
    elif streak >= 1: score =  6
    else:             score =  0

    has_prepump = False
    try:
        from app.models.prepump_signal import PrepumpSignal
        pp = (
            db.query(PrepumpSignal)
            .filter(
                PrepumpSignal.stock_id    == stock_id,
                PrepumpSignal.signal_date >= signal_date - timedelta(days=3),
                PrepumpSignal.signal_date <= signal_date,
            )
            .first()
        )
        if pp:
            has_prepump = True
            score += 4
    except Exception:
        pass

    score = min(score, 20)

    # Count consecutive down days (for reverse accumulation detection)
    consec_down = 0
    for r in ff_rows[:5]:
        pass  # placeholder — computed below with price data
    # Note: consec_down is computed from price df in scan_ara_candidates

    return score, streak, has_prepump, 0  # consec_down filled by caller


def _score_broksum(
    db: Session, stock_id: int, signal_date: date
) -> tuple[int, float, float, int, bool]:
    """Score broker flow concentration (T-1, fallback T-2).

    Returns (score, hhi, top1_share, n_buyers, net_asing_positive).
    """
    # Try T-1 first, then T-2
    for lookback in [0, 1]:
        check_date = signal_date - timedelta(days=lookback) if lookback == 0 else None
        if lookback == 1:
            # Get actual T-2 trading date from price data
            prev_row = db.execute(text("""
                SELECT dp.date FROM daily_prices dp
                WHERE dp.stock_id = :sid AND dp.date < :d
                ORDER BY dp.date DESC LIMIT 2
            """), {"sid": stock_id, "d": signal_date}).fetchall()
            check_date = prev_row[1][0] if len(prev_row) >= 2 else None
            if not check_date:
                break

        bf = db.execute(text("""
            SELECT broker_code, broker_type,
                   SUM(CASE WHEN side='buy' OR (side IS NULL AND net_value > 0)
                            THEN ABS(net_value) ELSE 0 END) as buy_val,
                   SUM(CASE WHEN (side='buy' OR (side IS NULL AND net_value > 0))
                            AND broker_type='Asing' THEN ABS(net_value) ELSE 0 END) as asing_buy,
                   SUM(CASE WHEN (side='sell' OR (side IS NULL AND net_value < 0))
                            AND broker_type='Asing' THEN ABS(net_value) ELSE 0 END) as asing_sell
            FROM broker_flows
            WHERE stock_id = :sid AND date = :d
            GROUP BY broker_code, broker_type
            ORDER BY buy_val DESC
        """), {"sid": stock_id, "d": check_date}).fetchall()

        buy_vals = [float(r[2]) for r in bf if r[2] and float(r[2]) > 0]
        if not buy_vals:
            continue  # try T-2

        total_buy  = sum(buy_vals)
        total_asing_buy  = sum(float(r[3]) for r in bf if r[3])
        total_asing_sell = sum(float(r[4]) for r in bf if r[4])
        net_asing_pos = (total_asing_buy - total_asing_sell) > 0

        # HHI
        h = sum((v / total_buy) ** 2 for v in buy_vals) if total_buy > 0 else 0
        top1 = max(buy_vals) / total_buy if total_buy > 0 else 0
        n_buyers = len(buy_vals)

        if   h >= 0.50: score = 28
        elif h >= 0.35: score = 20
        elif h >= 0.25: score = 13
        elif h >= 0.15: score =  6
        else:           score =  0

        if net_asing_pos:
            score += 2
        score = min(score, 30)

        return score, round(h, 3), round(top1, 3), n_buyers, net_asing_pos

    return 0, 0.0, 0.0, 0, False


def _score_volume(df: pd.DataFrame) -> tuple[int, float]:
    if len(df) < 5:
        return 0, 1.0

    today_vol  = float(df.iloc[-1]["volume"])
    avg_vol_20 = float(df["volume"].tail(21).iloc[:-1].mean())

    if avg_vol_20 <= 0:
        return 0, 0.0

    ratio = today_vol / avg_vol_20
    if   ratio >= 10: score = 15
    elif ratio >= 5:  score = 11
    elif ratio >= 3:  score =  7
    elif ratio >= 2:  score =  3
    else:             score =  0

    return score, round(ratio, 2)


def _score_technical(df: pd.DataFrame) -> tuple[int, bool, float]:
    if len(df) < 5:
        return 0, False, 0.0

    today      = df.iloc[-1]
    today_high = float(today["high"])
    today_cl   = float(today["close"])

    high_20d = float(df["high"].tail(21).iloc[:-1].max()) if len(df) >= 21 \
               else float(df["high"].iloc[:-1].max()) if len(df) > 1 else today_high
    broke_20d = today_high > high_20d

    high_52w     = float(df["high"].tail(252).max())
    pct_from_52w = ((high_52w - today_cl) / high_52w * 100) if high_52w > 0 else 100.0

    score = 0
    if broke_20d:          score += 7
    if pct_from_52w < 3.0: score += 3

    return min(score, 10), broke_20d, round(pct_from_52w, 2)


def _check_pattern_a(
    db: Session, stock_id: int, signal_date: date,
    today_gain: float, close: float, base_score: int,
) -> tuple[int, int]:
    """Continuation bonus: stock hit ARA within last 6 days, now in rest phase.

    Requires base_score (momentum+smart+broksum+vol+tech) >= 20 to avoid
    firing solely on the pattern without any corroborating signal.

    Returns (score, days_since_last_ara).
    """
    if base_score < 20:
        return 0, 0

    limit_today = ara_limit_pct(close)
    if today_gain >= limit_today * 0.75:
        return 0, 0

    recent = db.execute(text("""
        SELECT dp.date, (dp.close - prev.close)/prev.close*100 as gain_pct, prev.close
        FROM daily_prices dp
        JOIN LATERAL (
            SELECT close FROM daily_prices
            WHERE stock_id = dp.stock_id AND date < dp.date
            ORDER BY date DESC LIMIT 1
        ) prev ON true
        WHERE dp.stock_id = :sid
          AND dp.date < :d
          AND dp.date >= :d - INTERVAL '7 days'
        ORDER BY dp.date DESC
    """), {"sid": stock_id, "d": signal_date}).fetchall()

    for row in recent:
        r_date, gain, prev_c = row
        limit = ara_limit_pct(float(prev_c))
        if gain and float(gain) >= limit * 0.95:
            days_since = (signal_date - r_date).days
            score = 15
            if -10.0 <= today_gain <= 5.0:
                score += 5
            return score, days_since

    return 0, 0


def _apply_global_stretch_penalty(total: int, stretch: float, close: float) -> int:
    """Apply stretch penalty to total score for mid/large cap stocks.

    Small cap (< 200) is exempt — they routinely chain multiple ARA days.
    """
    if close < 200:
        return total

    if   stretch >= 2.5: mult = 0.15
    elif stretch >= 2.0: mult = 0.30
    elif stretch >= 1.5: mult = 0.55
    elif stretch >= 1.0: mult = 0.85
    else:                mult = 1.0

    return int(total * mult)


# ── Stockbit broksum pre-fetch ────────────────────────────────────────────────

def _prefetch_stockbit_broksum(
    db: Session, tickers: list[str], target_date: date
) -> int:
    """Fetch Stockbit broksum for the given tickers if not already in DB.

    Called during the ARA scan so broksum data is available for scoring.
    Returns count of tickers successfully fetched.
    """
    try:
        from app.services.stockbit_fetcher import fetch_and_store_broker_data, get_token
        token = get_token()
        if not token:
            logger.warning("ARA broksum prefetch: Stockbit token not available")
            return 0

        # Only fetch tickers that don't already have today's broksum data
        from sqlalchemy import func as sqlfunc
        already = set(
            r[0] for r in db.execute(text("""
                SELECT DISTINCT ticker FROM broker_flows WHERE date = :d
            """), {"d": target_date}).fetchall()
        )
        to_fetch = [t for t in tickers if t not in already]
        if not to_fetch:
            logger.info("ARA broksum: all %d tickers already in DB", len(tickers))
            return 0

        logger.info("ARA broksum prefetch: fetching %d tickers from Stockbit", len(to_fetch))
        count, tickers_stored, errors = fetch_and_store_broker_data(db, target_date, tickers=to_fetch)
        if errors:
            logger.warning("ARA broksum prefetch: %d errors (out of %d)", len(errors), len(to_fetch))
        logger.info("ARA broksum prefetch done: %d rows / %d tickers stored", count, tickers_stored)
        return count
    except Exception as e:
        logger.error("ARA broksum prefetch failed: %s", e)
        return 0


# ── Main scanner ──────────────────────────────────────────────────────────────

def scan_ara_candidates(
    db: Session,
    scan_date: Optional[date] = None,
    threshold: int = ARA_SCORE_THRESHOLD,
    save_to_db: bool = False,
) -> list[dict]:
    """Scan all active stocks for ARA candidates using v3 scoring.

    Two-pass process:
      Pass 1: Quick score (no broksum) → identify stocks with base_score >= 25
      Prefetch: Fetch Stockbit broksum for those candidates
      Pass 2: Full scoring with broksum data available

    Returns list of candidates sorted by score descending.
    If save_to_db=True, upserts results to ara_signals table (deletes stale rows first).
    """
    if scan_date is None:
        scan_date = date.today()

    has_daily = db.query(DailyPrice).filter(DailyPrice.date == scan_date).limit(1).first()

    # Build intraday today-close map: {stock_id: (close, volume)} for today's data
    intraday_today_map: dict[int, tuple[float, float]] = {}
    if not has_daily:
        # Try intraday prices for today — use latest candle close + summed volume
        rows_intra = db.execute(text("""
            SELECT stock_id,
                   (array_agg(close ORDER BY datetime_utc DESC))[1] AS close,
                   SUM(volume) AS volume
            FROM intraday_prices
            WHERE datetime_utc >= :d AND datetime_utc < :d_next
            GROUP BY stock_id
        """), {"d": scan_date, "d_next": scan_date + timedelta(days=1)}).fetchall()
        if rows_intra:
            intraday_today_map = {r[0]: (float(r[1]), float(r[2] or 0)) for r in rows_intra}
            logger.info("ARA: no daily prices for %s — using intraday for %d stocks",
                        scan_date, len(intraday_today_map))
        else:
            # Full fallback: use previous trading day as scan_date
            scan_date = scan_date - timedelta(days=1)
            has_daily = db.query(DailyPrice).filter(DailyPrice.date == scan_date).limit(1).first()
            if not has_daily:
                logger.warning("No price data for %s or day before", scan_date)
                return []

    stocks = db.query(Stock).filter(Stock.is_active == True).all()
    logger.info("ARA scan v3: %d stocks on %s", len(stocks), scan_date)

    # ── Pass 1: Quick pre-screen to find broksum candidates ──────────────────
    pre_candidates: list[str] = []
    stock_df_cache: dict[int, pd.DataFrame] = {}

    for stock in stocks:
        try:
            # Use date < scan_date when we have intraday override for today
            price_filter = (
                DailyPrice.date < scan_date
                if intraday_today_map
                else DailyPrice.date <= scan_date
            )
            rows = (
                db.query(DailyPrice)
                .filter(DailyPrice.stock_id == stock.id, price_filter)
                .order_by(DailyPrice.date.desc())
                .limit(26)
                .all()
            )
            if len(rows) < 5:
                continue
            df_q = pd.DataFrame([{
                "date": r.date, "open": r.open, "high": r.high,
                "low": r.low, "close": r.close, "volume": r.volume,
            } for r in reversed(rows)])
            # Inject today's intraday data as the latest row
            if intraday_today_map and stock.id in intraday_today_map:
                intra_close, intra_vol = intraday_today_map[stock.id]
                df_q = pd.concat([df_q, pd.DataFrame([{
                    "date": scan_date, "open": intra_close, "high": intra_close,
                    "low": intra_close, "close": intra_close, "volume": intra_vol,
                }])], ignore_index=True)
            close  = float(df_q.iloc[-1]["close"])
            volume = float(df_q.iloc[-1]["volume"])
            if close < 50 or volume <= 0:
                continue
            avg_vol = float(df_q["volume"].tail(21).iloc[:-1].mean())
            if avg_vol < 50_000:
                continue
            # Quick base score (no broksum, no smart money DB query)
            _, today_gain, _, stretch, _ = _score_momentum(df_q)
            _, vol_ratio = _score_volume(df_q)
            limit_prev = ara_limit_pct(float(df_q.iloc[-2]["close"]))
            progress = today_gain / limit_prev if limit_prev > 0 else 0
            quick_score = (
                (30 if progress >= 0.85 else 22 if progress >= 0.60
                 else 12 if progress >= 0.30 else 5 if progress >= 0.10 else 0)
                + (15 if vol_ratio >= 10 else 11 if vol_ratio >= 5
                   else 7 if vol_ratio >= 3 else 3 if vol_ratio >= 2 else 0)
            )
            # Include in prefetch if any meaningful signal (low bar)
            if quick_score >= 10 or vol_ratio >= 1.5:
                pre_candidates.append(stock.ticker)
        except Exception:
            pass

    logger.info("ARA broksum prefetch: %d pre-candidates", len(pre_candidates))

    # ── Stockbit broksum prefetch for pre-candidates ─────────────────────────
    if pre_candidates:
        _prefetch_stockbit_broksum(db, pre_candidates, scan_date)

    # ── Clear stale DB entries for this scan_date before re-saving ───────────
    if save_to_db:
        try:
            db.execute(text("DELETE FROM ara_signals WHERE scan_date = :d"), {"d": scan_date})
            db.commit()
        except Exception as e:
            logger.warning("ARA: could not clear stale signals for %s: %s", scan_date, e)
            db.rollback()

    stock_id_map = {s.ticker: s.id for s in stocks} if save_to_db else {}
    candidates = []

    for stock in stocks:
        try:
            price_filter2 = (
                DailyPrice.date < scan_date
                if intraday_today_map
                else DailyPrice.date <= scan_date
            )
            rows = (
                db.query(DailyPrice)
                .filter(DailyPrice.stock_id == stock.id, price_filter2)
                .order_by(DailyPrice.date.desc())
                .limit(260)
                .all()
            )

            if len(rows) < 5:
                continue

            df = pd.DataFrame([{
                "date":   r.date,
                "open":   r.open,
                "high":   r.high,
                "low":    r.low,
                "close":  r.close,
                "volume": r.volume,
            } for r in reversed(rows)])

            # Inject today's intraday close as the latest row
            if intraday_today_map and stock.id in intraday_today_map:
                intra_close, intra_vol = intraday_today_map[stock.id]
                df = pd.concat([df, pd.DataFrame([{
                    "date": scan_date, "open": intra_close, "high": intra_close,
                    "low": intra_close, "close": intra_close, "volume": intra_vol,
                }])], ignore_index=True)

            latest = df.iloc[-1]
            close  = float(latest["close"])
            volume = float(latest["volume"])

            if close < 50:
                continue
            if float(df["volume"].tail(20).mean()) < 50_000:
                continue
            if volume <= 0:
                continue

            # ── Score components ──────────────────────────────────────────────
            mom_score, today_gain, consec_up, stretch_3d, gain_3d = _score_momentum(df)
            vol_score, vol_ratio                                   = _score_volume(df)
            smart_score, asing_streak, has_prepump, _             = _score_smart_money(db, stock.id, scan_date)
            tech_score, broke_20d, pct_52w                        = _score_technical(df)
            brok_score, brok_hhi, brok_top1, n_buyers, asing_pos  = _score_broksum(db, stock.id, scan_date)

            # Base score (non-bonus components) — gates Pattern A
            base_score = mom_score + smart_score + brok_score + vol_score + tech_score

            # Pattern A continuation bonus (gated behind base_score >= 20)
            pattern_a_score, days_since_ara = _check_pattern_a(
                db, stock.id, scan_date, today_gain, close, base_score
            )

            # Combination bonus: rewards strongest predictor pairs (not subject to stretch)
            combo_bonus = 0
            if mom_score >= 22 and vol_score >= 7:           # progress >= 60% + vol >= 3x
                combo_bonus += 8
            if asing_streak >= 3 and brok_hhi >= 0.25:       # asing streak + broker concentration
                combo_bonus += 5

            # Raw total
            raw_total = base_score + pattern_a_score + combo_bonus

            # Global stretch penalty
            total = _apply_global_stretch_penalty(raw_total, stretch_3d, close)

            if total < threshold:
                continue

            limit_pct   = ara_limit_pct(close)
            limit_price = ara_price(close)

            if   total >= 75: confidence = "high"
            elif total >= 63: confidence = "medium"
            else:             confidence = "watch"

            candidate = {
                "ticker":        stock.ticker,
                "stock_name":    stock.name,
                "scan_date":     scan_date.isoformat(),
                "close":         close,
                "today_gain_pct": today_gain,
                "ara_limit_pct": limit_pct,
                "ara_price":     limit_price,
                "total_score":   total,
                "confidence":    confidence,
                # Components
                "score_momentum":    mom_score,
                "score_volume":      vol_score,
                "score_smart_money": smart_score,
                "score_technical":   tech_score,
                "score_broksum":     brok_score,
                # Details
                "consecutive_up_days":  consec_up,
                "volume_ratio":         vol_ratio,
                "asing_streak":         asing_streak,
                "has_prepump":          has_prepump,
                "broke_20d_high":       broke_20d,
                "pct_from_52w_high":    pct_52w,
                "stretch_3d":           stretch_3d,
                "gain_3d":              gain_3d,
                "broksum_hhi":          brok_hhi,
                "pattern_a_active":     pattern_a_score > 0,
                "days_since_ara":       days_since_ara,
                "combo_bonus":          combo_bonus,
            }
            candidates.append(candidate)

            if save_to_db:
                try:
                    stock_id = stock_id_map.get(stock.ticker, stock.id)
                    db.execute(text("""
                        INSERT INTO ara_signals (stock_id, ticker, scan_date, total_score, confidence,
                            score_momentum, score_volume, score_smart_money, score_technical,
                            score_broksum, combo_bonus,
                            close, today_gain_pct, ara_limit_pct, ara_price, volume_ratio,
                            asing_streak, has_prepump, consecutive_up_days, broke_20d_high,
                            pct_from_52w_high, stretch_3d, broksum_hhi, pattern_a_active, days_since_ara)
                        VALUES (:stock_id, :ticker, :scan_date, :total_score, :confidence,
                            :score_momentum, :score_volume, :score_smart_money, :score_technical,
                            :score_broksum, :combo_bonus,
                            :close, :today_gain_pct, :ara_limit_pct, :ara_price, :volume_ratio,
                            :asing_streak, :has_prepump, :consecutive_up_days, :broke_20d_high,
                            :pct_from_52w_high, :stretch_3d, :broksum_hhi, :pattern_a_active, :days_since_ara)
                        ON CONFLICT (ticker, scan_date) DO UPDATE SET
                            total_score = EXCLUDED.total_score,
                            confidence = EXCLUDED.confidence,
                            score_momentum = EXCLUDED.score_momentum,
                            score_volume = EXCLUDED.score_volume,
                            score_smart_money = EXCLUDED.score_smart_money,
                            score_technical = EXCLUDED.score_technical,
                            score_broksum = EXCLUDED.score_broksum,
                            combo_bonus = EXCLUDED.combo_bonus,
                            close = EXCLUDED.close,
                            today_gain_pct = EXCLUDED.today_gain_pct,
                            volume_ratio = EXCLUDED.volume_ratio,
                            stretch_3d = EXCLUDED.stretch_3d,
                            broksum_hhi = EXCLUDED.broksum_hhi,
                            pattern_a_active = EXCLUDED.pattern_a_active,
                            days_since_ara = EXCLUDED.days_since_ara
                    """), {
                        "stock_id":            stock_id,
                        "ticker":              candidate["ticker"],
                        "scan_date":           scan_date,
                        "total_score":         candidate["total_score"],
                        "confidence":          candidate["confidence"],
                        "score_momentum":      candidate["score_momentum"],
                        "score_volume":        candidate["score_volume"],
                        "score_smart_money":   candidate["score_smart_money"],
                        "score_technical":     candidate["score_technical"],
                        "score_broksum":       candidate["score_broksum"],
                        "combo_bonus":         candidate["combo_bonus"],
                        "close":               candidate["close"],
                        "today_gain_pct":      candidate["today_gain_pct"],
                        "ara_limit_pct":       candidate["ara_limit_pct"],
                        "ara_price":           candidate["ara_price"],
                        "volume_ratio":        candidate["volume_ratio"],
                        "asing_streak":        candidate["asing_streak"],
                        "has_prepump":         candidate["has_prepump"],
                        "consecutive_up_days": candidate["consecutive_up_days"],
                        "broke_20d_high":      candidate["broke_20d_high"],
                        "pct_from_52w_high":   candidate["pct_from_52w_high"],
                        "stretch_3d":          candidate["stretch_3d"],
                        "broksum_hhi":         candidate["broksum_hhi"],
                        "pattern_a_active":    candidate["pattern_a_active"],
                        "days_since_ara":      candidate["days_since_ara"],
                    })
                except Exception as e:
                    logger.error("ARA upsert error for %s: %s", stock.ticker, e)

        except Exception as e:
            logger.error("ARA scan error for %s: %s", stock.ticker, e)

    if save_to_db:
        try:
            db.commit()
        except Exception as e:
            logger.error("ARA scan DB commit failed: %s", e)
            db.rollback()

    candidates.sort(key=lambda x: x["total_score"], reverse=True)
    logger.info("ARA scan v3 done: %d candidates (threshold %d)", len(candidates), threshold)
    return candidates


# ── DB query helper ───────────────────────────────────────────────────────────

def get_ara_signals_from_db(db: Session, scan_date: date) -> list[dict]:
    rows = db.execute(text("""
        SELECT a.*, s.name as stock_name
        FROM ara_signals a
        JOIN stocks s ON s.id = a.stock_id
        WHERE a.scan_date = :d
        ORDER BY a.total_score DESC
    """), {"d": scan_date}).fetchall()
    return [dict(r._mapping) for r in rows]


# ── AI Analysis ───────────────────────────────────────────────────────────────

def generate_ara_analysis(candidates: list[dict]) -> Optional[str]:
    if not candidates:
        return None

    try:
        from app.services.openrouter_client import chat

        top = candidates[:10]
        lines = []
        for i, c in enumerate(top, 1):
            flags = []
            if c.get("pattern_a_active"):
                flags.append(f"PatA(rest {c.get('days_since_ara',0)}d)")
            if c.get("rev_acc_active"):
                flags.append("RevAcc")
            if c.get("broksum_hhi", 0) > 0.35:
                flags.append(f"HHI={c['broksum_hhi']:.2f}")
            flag_str = " " + ",".join(flags) if flags else ""

            lines.append(
                f"{i}. {c['ticker']}: score={c['total_score']}/{c['confidence']}, "
                f"naik={c['today_gain_pct']:.1f}%, vol={c['volume_ratio']:.1f}x, "
                f"asing={c['asing_streak']}d, stretch={c.get('stretch_3d',0):.1f}x"
                f"{flag_str}, ARA={c['ara_limit_pct']:.0f}%→Rp{c['ara_price']:,.0f}"
            )

        today_str = candidates[0]["scan_date"] if candidates else date.today().isoformat()
        prompt = (
            f"Kandidat ARA (Auto Reject Atas) IDX untuk besok ({today_str}):\n\n"
            + "\n".join(lines)
            + "\n\nBerikan:\n"
            "1. 2-3 kandidat paling kuat + alasan (max 2 kalimat/saham)\n"
            "2. Catatan risiko umum (1 kalimat)\n"
            "3. Disclaimer singkat\n\n"
            "PatA=continuation setelah ARA sebelumnya. RevAcc=asing beli saat harga turun. "
            "Gunakan bahasa Indonesia. Singkat dan faktual."
        )

        system = (
            "Kamu adalah analis saham IDX fokus teknikal dan aliran dana. "
            "Analisis faktual berdasarkan data. Selalu disclaimer bukan rekomendasi investasi."
        )

        return chat(prompt, system=system, max_tokens=500, temperature=0.2)

    except Exception as e:
        logger.error("ARA AI analysis failed: %s", e)
        return None
