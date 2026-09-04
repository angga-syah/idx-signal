"""Buy signal scoring engine combining technical and fundamental analysis."""
import logging
from datetime import date, timedelta
from typing import Optional

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.models.stock import Stock
from app.models.price import DailyPrice
from app.models.fundamental import FundamentalSnapshot
from app.models.signal import BuySignal, SignalStrategyDetail, SignalTracking
from app.services.technical import calculate_all_indicators
from app.config import settings

logger = logging.getLogger(__name__)

TRACKING_DAYS = [1, 3, 5, 10, 20, 30, 40, 50, 60, 70, 80, 90]


def nth_trading_day(start: date, n: int) -> date:
    """Return the nth TRADING day after start (skips Saturday & Sunday).
    e.g. nth_trading_day(Monday, 5) = the following Monday (5 trading days later).
    """
    d = start
    count = 0
    while count < n:
        d += timedelta(days=1)
        if d.weekday() < 5:  # Mon-Fri only
            count += 1
    return d


def load_prices_as_df(db: Session, stock_id: int, limit: int = 500, as_of_date: Optional[date] = None) -> pd.DataFrame:
    """Load price data from DB into a pandas DataFrame.

    Args:
        as_of_date: If set, only load prices up to and including this date.
                    Critical for backtesting to prevent look-ahead bias.
    """
    query = (
        db.query(DailyPrice)
        .filter(DailyPrice.stock_id == stock_id)
    )
    if as_of_date:
        query = query.filter(DailyPrice.date <= as_of_date)

    # Get the LATEST N records: order desc to get newest first, then reverse
    prices = query.order_by(DailyPrice.date.desc()).limit(limit).all()
    prices.reverse()  # back to chronological (ascending) order

    if not prices:
        return pd.DataFrame()

    data = [{
        "date": p.date,
        "open": p.open,
        "high": p.high,
        "low": p.low,
        "close": p.close,
        "volume": p.volume,
    } for p in prices]

    df = pd.DataFrame(data)
    df.set_index("date", inplace=True)
    return df


def score_technical(df: pd.DataFrame) -> tuple[float, list[dict]]:
    """Score technical indicators v5. Returns (score, strategy_details).

    Optimized through 6 rounds of backtesting on IDX data (Jul 2025 - Feb 2026).
    v5 key findings (lab5 + lab6):
    - 50d breakout is the foundation (D5 WR=53.4%, Avg=+8.43%)
    - ATR 3-5% is the sweet spot (D5 WR=58.2% at ATR 3-4%)
    - Tight consolidation → breakout is #1 pattern (D1 WR=63%, D5 WR=57.6%)
    - Ch>=5% + ATR<5% on 50d BO = D5 WR=57.6%, Avg=+13.41%
    - Breakout margin 5-10% above 50d high is optimal (WR=57.7%)
    - Volume 1-3x is BETTER than 3-5x within breakouts
    - Previous day also up adds ~1% WR
    - Entry at close >> next-day open (gap eats +3%)
    """
    if len(df) < 50:
        return 0, []

    details = []
    latest = df.iloc[-1]
    prev = df.iloc[-2] if len(df) > 1 else latest

    price_up = latest["close"] > prev["close"]
    daily_change = (latest["close"] - prev["close"]) / prev["close"] * 100 if prev["close"] > 0 else 0
    vol_ratio = latest.get("volume_ratio")
    has_vol_ratio = not pd.isna(vol_ratio)

    # Pre-compute ATR percentage
    atr_val = latest.get("atr_14", 0)
    atr_pct = (atr_val / latest["close"] * 100) if not pd.isna(atr_val) and latest["close"] > 0 else 5.0

    # Previous day also up (adds ~1% WR)
    prev_prev = df.iloc[-3] if len(df) > 2 else prev
    prev_day_up = prev["close"] > prev_prev["close"]

    # --- Pre-compute shared signals used across multiple sections ---

    # Consecutive up days
    prev2 = df.iloc[-3] if len(df) > 2 else prev
    prev3 = df.iloc[-4] if len(df) > 3 else prev2
    prev2_up   = prev_day_up and (prev["close"] > prev2["close"])
    consec_up3 = prev2_up   and (prev2["close"] > prev3["close"])

    # Golden align — checks full EMA stack in order
    ema5  = latest.get("ema_5")
    ema10 = latest.get("ema_10")
    ema20 = latest.get("ema_20")
    ema50 = latest.get("ema_50")
    ema200 = latest.get("ema_200")
    _emas_valid = not any(pd.isna(v) for v in [ema5, ema10, ema20, ema50, ema200])
    golden_align_full = (
        _emas_valid and
        latest["close"] > ema5 > ema10 > ema20 > ema50 > ema200
    )
    golden_align_3 = (
        not pd.isna(ema20) and not pd.isna(ema50) and not pd.isna(ema200) and
        latest["close"] > ema20 > ema50 > ema200
    )

    # Short-term momentum (1m = 20d, 3m = 60d)
    mom1m = 0.0
    if len(df) >= 21:
        base = df.iloc[-21]["close"]
        mom1m = (latest["close"] - base) / base * 100 if base > 0 else 0.0

    mom3m = 0.0
    if len(df) >= 61:
        base = df.iloc[-61]["close"]
        mom3m = (latest["close"] - base) / base * 100 if base > 0 else 0.0

    # RSI-14
    rsi14 = latest.get("rsi_14")
    has_rsi = rsi14 is not None and not pd.isna(rsi14)

    # --- 1. BREAKOUT (0-25) --- [50d BO is THE foundation: WR=53.4%]
    bo_score = 0
    bo_reasons = []

    is_20d_breakout = False
    is_50d_breakout = False
    breakout_margin = 0

    if len(df) >= 21:
        high_20d = df["high"].iloc[-21:-1].max()
        if latest["close"] > high_20d:
            is_20d_breakout = True
            bo_score += 5
            bo_reasons.append(f"20d breakout (prev high {high_20d:.0f})")

    if len(df) >= 51:
        high_50d = df["high"].iloc[-51:-1].max()
        if latest["close"] > high_50d:
            is_50d_breakout = True
            breakout_margin = (latest["close"] - high_50d) / high_50d * 100
            bo_score = 12  # replaces 20d score
            bo_reasons = [f"50d breakout! (prev high {high_50d:.0f}, margin +{breakout_margin:.1f}%)"]

            # Breakout margin 5-10% is the sweet spot (WR=57.7%, Avg=+12.55%)
            if 5 <= breakout_margin < 10:
                bo_score += 5
                bo_reasons.append("Optimal breakout margin (5-10%)")
            elif 1 <= breakout_margin < 5:
                bo_score += 2
                bo_reasons.append("Moderate breakout margin")

    # Tight consolidation before breakout (avg daily range < 3% for 10 days)
    # This is the #1 pattern: D1 WR=63.3%, D5 WR=57.6%, Avg=+15.38%
    tight_consolidation = False
    if len(df) >= 11:
        prior_ranges = []
        for i in range(-11, -1):
            r = (df.iloc[i]["high"] - df.iloc[i]["low"]) / df.iloc[i]["close"] * 100
            prior_ranges.append(r)
        avg_prior_range = np.mean(prior_ranges)
        tight_consolidation = avg_prior_range < 3

        if tight_consolidation and (is_50d_breakout or is_20d_breakout):
            bo_score += 8
            bo_reasons.append(f"Tight consolidation breakout! (avg range {avg_prior_range:.1f}%)")

    bo_score = min(bo_score, 25)

    details.append({
        "strategy_name": "breakout",
        "category": "technical",
        "score": bo_score,
        "max_score": 25,
        "description": ", ".join(bo_reasons) if bo_reasons else "No breakout",
    })

    # --- 2. VOLATILITY QUALITY (0-10) --- [Backtest v6: atr_lt1 in 200/200 top combos]
    # ATR < 1% dominates ALL top buy signal combos (88% WR at D+5).
    # Previous "ATR 3-4% optimal" was wrong — that was based on small sample.
    vq_score = 0
    vq_reasons = []

    if atr_pct < 1:
        vq_score = 10
        vq_reasons.append(f"ATR {atr_pct:.1f}% (ultra-low vol, best WR)")
    elif atr_pct < 2:
        vq_score = 8
        vq_reasons.append(f"ATR {atr_pct:.1f}% (low volatility)")
    elif atr_pct < 3:
        vq_score = 6
        vq_reasons.append(f"ATR {atr_pct:.1f}% (moderate-low)")
    elif atr_pct < 4:
        vq_score = 4
        vq_reasons.append(f"ATR {atr_pct:.1f}% (moderate)")
    elif atr_pct < 5:
        vq_score = 2
        vq_reasons.append(f"ATR {atr_pct:.1f}% (high volatility)")
    else:
        vq_reasons.append(f"ATR {atr_pct:.1f}% (extreme volatility)")

    details.append({
        "strategy_name": "volatility_quality",
        "category": "technical",
        "score": vq_score,
        "max_score": 10,
        "description": ", ".join(vq_reasons) if vq_reasons else "No ATR data",
    })

    # --- 3. VOLUME (0-10) --- [1-3x best within breakouts, >5x is bad]
    vol_score = 0
    vol_reasons = []

    if has_vol_ratio and price_up:
        # Within breakouts, 1-3x is actually best (V1-1.5 WR=56.7%, V2-3 WR=56.3%)
        if 1 <= vol_ratio < 1.5:
            vol_score += 5
            vol_reasons.append(f"Volume {vol_ratio:.1f}x (normal, clean breakout)")
        elif 1.5 <= vol_ratio < 2:
            vol_score += 6
            vol_reasons.append(f"Volume {vol_ratio:.1f}x (above average)")
        elif 2 <= vol_ratio < 3:
            vol_score += 7
            vol_reasons.append(f"Volume {vol_ratio:.1f}x (strong)")
        elif 3 <= vol_ratio < 5:
            vol_score += 5
            vol_reasons.append(f"Volume {vol_ratio:.1f}x (high)")
        elif 5 <= vol_ratio < 10:
            vol_score += 2
            vol_reasons.append(f"Volume {vol_ratio:.1f}x (excessive)")
        elif vol_ratio >= 10:
            vol_score += 0
            vol_reasons.append(f"Volume {vol_ratio:.1f}x (extreme - distribution risk)")
    elif has_vol_ratio and not price_up and vol_ratio >= 2:
        vol_reasons.append(f"High volume on DOWN day (bearish)")

    # OBV confirmation
    if len(df) >= 10:
        obv_recent = df["obv"].tail(10)
        obv_clean = obv_recent.dropna()
        if len(obv_clean) >= 5:
            obv_slope = np.polyfit(range(len(obv_clean)), obv_clean.values, 1)[0]
            if obv_slope > 0:
                vol_score += 2
                vol_reasons.append("OBV trending up")

    vol_score = min(vol_score, 10)

    details.append({
        "strategy_name": "volume",
        "category": "technical",
        "score": vol_score,
        "max_score": 10,
        "description": ", ".join(vol_reasons) if vol_reasons else "No volume signal",
    })

    # --- 4. PRICE ACTION & MOMENTUM (0-20) ---
    # Period validator top combos:
    #   #1: atr_lt1 & consec_up3 & golden_align_full & mom1m_gt5  (Score=81.5, Bear=72%)
    #   #3: atr_lt1 & prev2_up & mom3m_gt10 & rsi14_gt70           (Score=79.0, Bear=68%)
    pa_score = 0
    pa_reasons = []

    # Daily change magnitude
    if daily_change >= 10:
        pa_score += 5
        pa_reasons.append(f"Big move +{daily_change:.1f}%")
    elif daily_change >= 7:
        pa_score += 7
        pa_reasons.append(f"Strong breakout move +{daily_change:.1f}%")
    elif daily_change >= 5:
        pa_score += 6
        pa_reasons.append(f"Solid move +{daily_change:.1f}%")
    elif daily_change >= 3:
        pa_score += 4
        pa_reasons.append(f"Up +{daily_change:.1f}%")
    elif daily_change > 0:
        pa_score += 1
        pa_reasons.append(f"Up +{daily_change:.1f}%")

    # Consecutive up days
    if consec_up3:
        pa_score += 4
        pa_reasons.append("3 consecutive up days")
    elif prev2_up:
        pa_score += 3
        pa_reasons.append("2 consecutive up days")
    elif prev_day_up:
        pa_score += 1
        pa_reasons.append("Previous day also up")

    # Strong close (close in upper 25% of day's range)
    day_range = latest["high"] - latest["low"]
    if day_range > 0:
        close_pos = (latest["close"] - latest["low"]) / day_range
        if close_pos > 0.9:
            pa_score += 2
            pa_reasons.append(f"Very strong close ({close_pos:.0%})")
        elif close_pos > 0.75:
            pa_score += 1
            pa_reasons.append(f"Strong close ({close_pos:.0%})")

    # 1-month momentum — mom1m_gt5 in period-consistent #1 combo (Score=81.5)
    if mom1m > 10:
        pa_score += 4
        pa_reasons.append(f"Strong 1m momentum (+{mom1m:.0f}%)")
    elif mom1m > 5:
        pa_score += 3
        pa_reasons.append(f"1m momentum (+{mom1m:.0f}%)")
    elif mom1m > 2:
        pa_score += 1
        pa_reasons.append(f"1m uptrend (+{mom1m:.0f}%)")

    # 3-month momentum — mom3m_gt10 in period-consistent #3 combo (Score=79.0)
    if mom3m > 20:
        pa_score += 4
        pa_reasons.append(f"Strong 3m momentum (+{mom3m:.0f}%)")
    elif mom3m > 10:
        pa_score += 3
        pa_reasons.append(f"3m momentum (+{mom3m:.0f}%)")

    # 6-month momentum (longer-term trend confirmation)
    mom6m = 0.0
    if len(df) >= 126:
        base6 = df.iloc[-126]["close"]
        mom6m = (latest["close"] - base6) / base6 * 100 if base6 > 0 else 0.0
        if mom6m > 50:
            pa_score += 3
            pa_reasons.append(f"Strong 6m momentum (+{mom6m:.0f}%)")
        elif mom6m > 30:
            pa_score += 2
            pa_reasons.append(f"6m momentum (+{mom6m:.0f}%)")

    pa_score = min(pa_score, 20)

    details.append({
        "strategy_name": "price_action",
        "category": "technical",
        "score": pa_score,
        "max_score": 20,
        "description": ", ".join(pa_reasons) if pa_reasons else "No price action signal",
    })

    # --- 5. TREND ALIGNMENT (0-10) ---
    # Period validator: golden_align_full in #1 combo (Score=81.5)
    #                   ema50_gt_ema200 in #4 combo (Score=79.0)
    #                   rsi14_gt70 in #3-10 combos (Score=79.0)
    trend_score = 0
    trend_reasons = []

    # Golden align full: close > ema5 > ema10 > ema20 > ema50 > ema200 (period #1 combo)
    if golden_align_full:
        trend_score += 8
        trend_reasons.append("Golden align full (close>EMA5>10>20>50>200)")
    elif golden_align_3:
        trend_score += 5
        trend_reasons.append("Golden align (close>EMA20>50>200)")
    elif not pd.isna(ema20) and not pd.isna(ema50):
        if latest["close"] > ema20 > ema50:
            trend_score += 3
            trend_reasons.append("Price > EMA20 > EMA50")
        elif latest["close"] > ema20:
            trend_score += 1
            trend_reasons.append("Price > EMA20")

    # RSI momentum — rsi14_gt70 in period-consistent combos #3-10 (Score=79.0)
    if has_rsi:
        if rsi14 > 70:
            trend_score += 3
            trend_reasons.append(f"RSI {rsi14:.0f} (strong momentum)")
        elif rsi14 > 60:
            trend_score += 1
            trend_reasons.append(f"RSI {rsi14:.0f} (bullish)")
        elif rsi14 < 30:
            trend_score -= 2
            trend_reasons.append(f"RSI {rsi14:.0f} (oversold, caution)")

    # MACD histogram expanding
    macd_hist = latest.get("macd_histogram")
    prev_hist = prev.get("macd_histogram")
    if not pd.isna(macd_hist) and not pd.isna(prev_hist):
        if macd_hist > 0 and macd_hist > prev_hist:
            trend_score += 2
            trend_reasons.append("MACD expanding")

    trend_score = min(trend_score, 10)

    details.append({
        "strategy_name": "trend",
        "category": "technical",
        "score": trend_score,
        "max_score": 10,
        "description": ", ".join(trend_reasons) if trend_reasons else "No trend alignment",
    })

    # --- 6. PENALTY --- [Reduce score for dangerous conditions]
    penalty = 0
    penalty_reasons = []

    # Extremely high volume = distribution
    if has_vol_ratio and vol_ratio >= 10 and daily_change > 10:
        penalty += 5
        penalty_reasons.append(f"Extreme vol+move ({vol_ratio:.0f}x, +{daily_change:.0f}%) - distribution risk")

    # Death cross
    if not pd.isna(ema50) and not pd.isna(ema200):
        if ema50 < ema200:
            penalty += 3
            penalty_reasons.append("Death cross")

    # Not an up day
    if not price_up:
        penalty += 15
        penalty_reasons.append("Not an up day")

    # Very high ATR = too volatile
    if atr_pct >= 8:
        penalty += 3
        penalty_reasons.append(f"Very high volatility (ATR {atr_pct:.1f}%)")

    if penalty_reasons:
        details.append({
            "strategy_name": "penalty",
            "category": "technical",
            "score": -penalty,
            "max_score": 0,
            "description": ", ".join(penalty_reasons),
        })

    # --- 7. COMBO BONUS --- [Period-validated patterns from consistency analysis]
    # Period validator top combos (tested year-by-year 2015-2026):
    #   #1 Score=81.5: atr_lt1 & consec_up3 & golden_align_full & mom1m_gt5  (Bear=72%)
    #   #2 Score=81.5: atr_lt1 & prev2_up   & golden_align_full & mom1m_gt5  (Bear=72%)
    #   #3 Score=79.0: atr_lt1 & prev2_up   & mom3m_gt10 & rsi14_gt70        (Bear=68%)
    combo_score = 0
    combo_reasons = []

    # PATTERN #1 (Score=81.5): atr_lt1 + consec_up3 + golden_align_full + mom1m_gt5
    # 0 failing years across 2015-2024, Bear WR=72%, IS WR=77.3%
    if atr_pct < 1 and consec_up3 and golden_align_full and mom1m > 5:
        combo_score += 15
        combo_reasons.append("BEST: Ultra-low vol + 3d up + full golden + 1m momentum (Score=81.5)")

    # PATTERN #2 (Score=81.5): atr_lt1 + prev2_up + golden_align_full + mom1m_gt5
    elif atr_pct < 1 and prev2_up and golden_align_full and mom1m > 5:
        combo_score += 15
        combo_reasons.append("BEST: Ultra-low vol + 2d up + full golden + 1m momentum (Score=81.5)")

    # PATTERN #3 (Score=79.0): atr_lt1 + mom3m_gt10 + rsi14_gt70 + (golden_align or ema50>ema200)
    elif atr_pct < 1 and mom3m > 10 and has_rsi and rsi14 > 70 and (
        golden_align_full or golden_align_3 or
        (not pd.isna(ema50) and not pd.isna(ema200) and ema50 > ema200)
    ):
        combo_score += 12
        combo_reasons.append("STRONG: Ultra-low vol + 3m momentum + RSI strong + trend (Score=79.0)")

    # PATTERN #4: Original v6 top combo — atr_lt1 + prev2_up/consec + mom6m_gt30
    # Still valid but lower score since period-consistency is less proven
    elif atr_pct < 1 and (prev2_up or consec_up3) and mom6m > 30:
        combo_score += 10
        combo_reasons.append("Good: Low-vol + consecutive up + 6m trend")

    # PATTERN #5: 50d BO margin 5-10% + tight consolidation + prev2_up
    if is_50d_breakout and tight_consolidation and prev2_up and 5 <= breakout_margin < 10:
        extra = min(8, 15 - combo_score)
        if extra > 0:
            combo_score += extra
            combo_reasons.append("Consolidation BO (50d margin 5-10% + tight + 2d up)")

    # PATTERN #6: 50d BO + tight consolidation + strong daily move
    elif is_50d_breakout and tight_consolidation and daily_change >= 7:
        extra = min(6, 15 - combo_score)
        if extra > 0:
            combo_score += extra
            combo_reasons.append("Explosion breakout (50d BO + tight + 7%+ move)")

    combo_score = min(combo_score, 15)

    if combo_reasons:
        details.append({
            "strategy_name": "combo_bonus",
            "category": "technical",
            "score": combo_score,
            "max_score": 15,
            "description": ", ".join(combo_reasons),
        })

    total = max(0, bo_score + vq_score + vol_score + pa_score + trend_score + combo_score - penalty)
    return total, details


def score_fundamental(snapshot: Optional[FundamentalSnapshot]) -> tuple[float, list[dict]]:
    """Score fundamental data. Returns (score, strategy_details)."""
    details = []

    if not snapshot:
        return 0, [{
            "strategy_name": "fundamental",
            "category": "fundamental",
            "score": 0,
            "max_score": 40,
            "description": "No fundamental data available",
        }]

    # --- 1. PBV (0-8) ---
    pbv_score = 0
    pbv_desc = "PBV unavailable"
    if snapshot.pbv is not None:
        if snapshot.pbv < 1.0:
            pbv_score = 8
            pbv_desc = f"PBV {snapshot.pbv:.2f} - Undervalued"
        elif snapshot.pbv < 1.5:
            pbv_score = 5
            pbv_desc = f"PBV {snapshot.pbv:.2f} - Fair value"
        elif snapshot.pbv < 3.0:
            pbv_score = 3
            pbv_desc = f"PBV {snapshot.pbv:.2f} - Moderate"
        else:
            pbv_score = 0
            pbv_desc = f"PBV {snapshot.pbv:.2f} - Premium"

    details.append({
        "strategy_name": "pbv",
        "category": "fundamental",
        "score": pbv_score,
        "max_score": 8,
        "description": pbv_desc,
    })

    # --- 2. PER (0-8) ---
    per_score = 0
    per_desc = "PER unavailable"
    if snapshot.per is not None and snapshot.per > 0:
        if snapshot.per <= 10:
            per_score = 8
            per_desc = f"PER {snapshot.per:.1f} - Cheap"
        elif snapshot.per <= 15:
            per_score = 5
            per_desc = f"PER {snapshot.per:.1f} - Fair"
        elif snapshot.per <= 25:
            per_score = 3
            per_desc = f"PER {snapshot.per:.1f} - Moderate"
        else:
            per_score = 0
            per_desc = f"PER {snapshot.per:.1f} - Expensive"
    elif snapshot.per is not None and snapshot.per < 0:
        per_desc = f"PER {snapshot.per:.1f} - Negative earnings"

    details.append({
        "strategy_name": "per",
        "category": "fundamental",
        "score": per_score,
        "max_score": 8,
        "description": per_desc,
    })

    # --- 3. Market Cap & Liquidity (0-8) ---
    mc_score = 0
    mc_desc = "Market cap unavailable"
    if snapshot.market_cap is not None:
        mc_t = snapshot.market_cap / 1e12  # convert to trillions IDR
        if mc_t >= 50:
            mc_score += 4
            mc_desc = f"Market Cap {mc_t:.1f}T - Large cap"
        elif mc_t >= 10:
            mc_score += 3
            mc_desc = f"Market Cap {mc_t:.1f}T - Mid cap"
        elif mc_t >= 1:
            mc_score += 2
            mc_desc = f"Market Cap {mc_t:.1f}T - Small cap"
        else:
            mc_score += 1
            mc_desc = f"Market Cap {mc_t * 1000:.0f}B - Micro cap"

    details.append({
        "strategy_name": "market_cap",
        "category": "fundamental",
        "score": mc_score,
        "max_score": 8,
        "description": mc_desc,
    })

    # --- 4. Piotroski F-Score (0-10) ---
    pio_score = 0
    pio_desc = "Piotroski unavailable"
    if snapshot.piotroski_score is not None:
        ps = snapshot.piotroski_score
        if ps >= 8:
            pio_score = 10
        elif ps >= 6:
            pio_score = 7
        elif ps >= 4:
            pio_score = 4
        pio_desc = f"Piotroski F-Score: {ps}/9"

    details.append({
        "strategy_name": "piotroski",
        "category": "fundamental",
        "score": pio_score,
        "max_score": 10,
        "description": pio_desc,
    })

    # --- 5. Growth & Quality (0-6) ---
    gq_score = 0
    gq_reasons = []

    if snapshot.earnings_growth is not None and snapshot.earnings_growth > 0:
        gq_score += 2
        gq_reasons.append(f"Earnings growth {snapshot.earnings_growth * 100:.1f}%")

    if snapshot.revenue_growth is not None and snapshot.revenue_growth > 0:
        gq_score += 2
        gq_reasons.append(f"Revenue growth {snapshot.revenue_growth * 100:.1f}%")

    if snapshot.roe is not None and snapshot.roe > 0.15:
        gq_score += 2
        gq_reasons.append(f"ROE {snapshot.roe * 100:.1f}%")

    details.append({
        "strategy_name": "growth_quality",
        "category": "fundamental",
        "score": gq_score,
        "max_score": 6,
        "description": ", ".join(gq_reasons) if gq_reasons else "No growth signals",
    })

    total = pbv_score + per_score + mc_score + pio_score + gq_score
    return total, details


def score_bandarmologi(db: Session, stock_id: int, signal_date: date) -> tuple[float, list[dict]]:
    """Score bandarmologi (smart money detection).

    Sources:
      A. IDX Foreign Flow — frequency ratio (freq_low) + net foreign direction
         Backtest v6: freq_low in 25/200 top buy combos. Best combo D+5=88%, D+20=90%.
      B. Stockbit BandarDetector — broker_accdist + number_broker_buysell
         Same data used in accumulation/prepump engines.

    Max score: 20 (was 10 — extended to include Stockbit)
    Hard block: BandarDetector "Dist"/"Strong Dist" → return 0 (distributing)
    """
    from app.models.foreign_flow import ForeignFlow
    from app.models.bandar_detector import BandarDetector

    details = []
    bandar_score = 0
    bandar_reasons = []

    # ── A. IDX Foreign Flow ───────────────────────────────────────────────────
    try:
        rows = (
            db.query(ForeignFlow)
            .filter(
                ForeignFlow.stock_id == stock_id,
                ForeignFlow.date <= signal_date,
            )
            .order_by(ForeignFlow.date.desc())
            .limit(25)
            .all()
        )
    except Exception:
        rows = []

    if len(rows) >= 5:
        rows_sorted = sorted(rows, key=lambda r: r.date)
        today_row = rows_sorted[-1]

        if (signal_date - today_row.date).days <= 5:
            freqs = [r.frequency for r in rows_sorted if r.frequency is not None and r.frequency > 0]
            if len(freqs) >= 5:
                today_freq = today_row.frequency or 0
                avg_freq_20d = np.mean(freqs[-20:]) if len(freqs) >= 20 else np.mean(freqs)

                if avg_freq_20d > 0:
                    freq_ratio = today_freq / avg_freq_20d

                    # freq_low: institutional-only trading (retail absent)
                    if freq_ratio < 0.30:
                        bandar_score += 8
                        bandar_reasons.append(f"Institutional trading (freq {freq_ratio:.0%} = smart money only)")
                    elif freq_ratio < 0.50:
                        bandar_score += 4
                        bandar_reasons.append(f"Low retail activity (freq {freq_ratio:.0%})")

            # Net foreign direction
            net = today_row.net_foreign or 0
            if net > 0:
                bandar_score += 2
                bandar_reasons.append(f"Foreign net buy +{net:,} shares")
            elif net < 0:
                bandar_score -= 2
                bandar_reasons.append(f"Foreign net sell {net:,} shares")

    # ── B. Stockbit BandarDetector ────────────────────────────────────────────
    try:
        bd_row = (
            db.query(BandarDetector)
            .filter(
                BandarDetector.stock_id == stock_id,
                BandarDetector.date >= signal_date - timedelta(days=3),
                BandarDetector.date <= signal_date,
            )
            .order_by(BandarDetector.date.desc())
            .first()
        )
        if bd_row:
            accdist = (bd_row.accdist or "").strip().lower()
            nbs = bd_row.number_broker_buysell or 0

            if "strong dist" in accdist or ("dist" in accdist and "acc" not in accdist):
                # Hard block: bandar distributing → override to 0
                details.append({
                    "strategy_name": "bandarmologi",
                    "category": "technical",
                    "score": 0,
                    "max_score": 20,
                    "description": f"BandarDetector: {bd_row.accdist} — distribusi (skip)",
                })
                return 0, details

            if "strong acc" in accdist:
                bandar_score += 8
                bandar_reasons.append(f"BandarDetector: Strong Acc")
            elif "acc" in accdist:
                bandar_score += 5
                bandar_reasons.append(f"BandarDetector: Acc")

            if nbs > 5:
                bandar_score += 3
                bandar_reasons.append(f"+{nbs} net broker buyers")
            elif nbs > 0:
                bandar_score += 1
    except Exception:
        pass

    bandar_score = max(0, min(bandar_score, 20))

    details.append({
        "strategy_name": "bandarmologi",
        "category": "technical",
        "score": bandar_score,
        "max_score": 20,
        "description": ", ".join(bandar_reasons) if bandar_reasons else "Normal activity",
    })
    return bandar_score, details


def classify_risk(market_cap: Optional[int], avg_volume: Optional[int], board: Optional[str]) -> str:
    risk = 0
    if market_cap is not None and market_cap < 1e12:
        risk += 2
    if avg_volume is not None and avg_volume < 500_000:
        risk += 2
    if board in ["Pemantauan Khusus", "Akselerasi"]:
        risk += 2

    if risk >= 5:
        return "very_high"
    elif risk >= 3:
        return "high"
    elif risk >= 1:
        return "medium"
    return "low"


def classify_market_cap(market_cap: Optional[int]) -> str:
    if not market_cap:
        return "unknown"
    if market_cap >= 50e12:
        return "large"
    if market_cap >= 10e12:
        return "mid"
    if market_cap >= 1e12:
        return "small"
    return "micro"


def is_premium_tier(df: pd.DataFrame, atr_pct: float) -> bool:
    """26-year walk-forward backtest (2026-06-30): on top of the 50d-breakout +
    tight-consolidation hard gate every signal already passes, this specific
    combo had the highest durable win rate found — win5 57.4% vs ~50% base,
    positive in every market era 2000-2026 including the worst stretches.
    Independent of total_score by design (validated as a standalone technical
    filter, not a score threshold).
    """
    if atr_pct >= 2:
        return False
    if len(df) < 61:
        return False
    close = df.iloc[-1]["close"]
    base3m = df.iloc[-61]["close"]
    mom3m = (close - base3m) / base3m if base3m > 0 else 0
    if mom3m <= 0.10:
        return False
    vol_ratio = df.iloc[-1].get("volume_ratio")
    if vol_ratio is None or pd.isna(vol_ratio):
        return False
    return 1 <= vol_ratio < 3


def had_prior_consolidation(df: pd.DataFrame, lookback: int = 5) -> bool:
    """Was the stock in a tight, above-all-MA consolidation (accumulation-like
    state) at any point in the `lookback` days BEFORE today's breakout?

    26-year walk-forward (2026-07-27, scratchpad wf_fix_attempt.py): this is
    NOT useful as its own buy trigger (pre-breakout consolidation alone has no
    edge — 26yr backtest 2026-06-30) but DOES meaningfully raise the win rate
    of the breakout signal itself when used as a confirmation: base breakout
    win5 42.6% -> 48.3% when preceded by consolidation, consistent across every
    era 2000-2026. (Redundant with premium_tier for already-premium signals —
    combining both showed no extra lift — so this is specifically valuable for
    upgrading the non-premium "base" tier signals.)
    """
    if len(df) < 61:
        return False
    close = df["close"]
    high = df["high"]
    low = df["low"]
    ema20, ema50, ema200 = df.get("ema_20"), df.get("ema_50"), df.get("ema_200")
    if ema20 is None or ema50 is None or ema200 is None:
        return False

    above_all_ma = (close > ema20) & (close > ema50) & (close > ema200)
    rng = (high - low) / close * 100
    avg_rng10 = rng.rolling(10).mean()
    tight = avg_rng10 < 3
    high50_prior = high.shift(1).rolling(50).max()
    not_yet_broken_out = close <= high50_prior

    consolidating = (tight & above_all_ma & not_yet_broken_out).fillna(False)
    # Exclude today (the breakout day itself) — look only at the prior window
    prior_window = consolidating.iloc[-1 - lookback:-1]
    return bool(prior_window.any())


def classify_confidence(total_score: float) -> str:
    """Classify signal confidence based on total score.
    Technical max = 90pts (v6), Fundamental max = 40pts, Total = 130pts.
    v6 scoring: breakout(25) + volatility(10) + volume(10) + price_action(20) + trend(10) + combo(15) = 90
    Bandarmologi bonus (0-10) added on top in generate_signal_for_stock.
    """
    if total_score >= 60:
        return "strong"
    if total_score >= 40:
        return "moderate"
    return "weak"


def calculate_trade_plan(close_price: float, atr: float) -> dict:
    """Trade plan tuned to the breakout edge's real D+5 horizon.

    26-year walk-forward (2026-06): the breakout edge peaks at D+3–D+5 (avg winner
    ~+3.3% by D+5) then bleeds out — holding to the old +20% target gave the edge
    back. So target the realistic D+5 swing: TP1 +6%, TP2 +12%, SL ~7%.
    """
    if atr <= 0 or close_price <= 0:
        atr = close_price * 0.05  # fallback 5%

    entry = close_price
    # Tighter stop now that the horizon is short (D+5): max of 2*ATR or 7%
    stop_loss = max(close_price - (2 * atr), close_price * 0.93)
    target_1 = close_price * 1.06  # +6%  — realistic first target by D+5
    target_2 = close_price * 1.12  # +12% — runner

    risk = entry - stop_loss
    rr_ratio = (target_1 - entry) / risk if risk > 0 else 0

    return {
        "entry_price": float(round(entry, 2)),
        "stop_loss": float(round(stop_loss, 2)),
        "target_1": float(round(target_1, 2)),
        "target_2": float(round(target_2, 2)),
        "risk_reward_ratio": float(round(rr_ratio, 2)),
    }


def generate_signal_for_stock(
    db: Session,
    stock: Stock,
    signal_date: date,
) -> Optional[BuySignal]:
    """Generate a buy signal for a single stock. Returns BuySignal if score >= threshold."""
    # Check if signal already exists
    existing = db.query(BuySignal).filter(
        BuySignal.stock_id == stock.id,
        BuySignal.signal_date == signal_date,
    ).first()
    if existing:
        return existing

    # Load price data (only up to signal_date to prevent look-ahead bias)
    df = load_prices_as_df(db, stock.id, limit=500, as_of_date=signal_date)
    if len(df) < 50:
        return None

    # --- Pre-filters: skip stocks that are clearly not buy candidates ---
    latest = df.iloc[-1]
    prev = df.iloc[-2] if len(df) > 1 else latest

    # Minimum average volume filter (100k shares/day)
    avg_vol_20 = df["volume"].tail(20).mean()
    if avg_vol_20 < 100_000:
        return None

    # Must have traded today (volume > 0)
    if latest["volume"] <= 0:
        return None

    # Minimum price filter (skip penny stocks below Rp 50)
    if latest["close"] < 10:
        return None

    # Stale price filter (skip stocks with same close price for 5+ days)
    if len(df) >= 5:
        last5_close = df["close"].tail(5)
        if last5_close.nunique() == 1:
            return None

    # MUST be an up day (backtesting: up day is required for all winning strategies)
    if latest["close"] <= prev["close"]:
        return None

    # Calculate indicators
    df = calculate_all_indicators(df)

    # ── HARD GATE: 50-day breakout only ───────────────────────────────────────
    # 26-year walk-forward (2026-06) proved the 50d breakout is the ONLY signal
    # condition with a durable forward edge (fwd5 +2.6%, positive in EVERY market
    # era incl. the negative 2026 market). Non-breakout up-days return ~the random
    # baseline (+0.5%). ATR<1% / BB-squeeze — the old engine's pillars — have NO
    # durable edge (= random across 26y). So we only fire on genuine 50d breakouts.
    if len(df) < 51:
        return None
    high_50d_prior = df["high"].iloc[-51:-1].max()
    if df.iloc[-1]["close"] <= high_50d_prior:
        return None

    # Score technical
    tech_score, tech_details = score_technical(df)

    # Get fundamental data
    fund_snapshot = (
        db.query(FundamentalSnapshot)
        .filter(FundamentalSnapshot.stock_id == stock.id)
        .order_by(FundamentalSnapshot.date.desc())
        .first()
    )
    fund_score, fund_details = score_fundamental(fund_snapshot)

    # Bandarmologi: smart money detection via foreign flow frequency
    bandar_score, bandar_details = score_bandarmologi(db, stock.id, signal_date)

    total_score = tech_score + fund_score + bandar_score

    if total_score < settings.SIGNAL_SCORE_THRESHOLD:
        return None

    latest = df.iloc[-1]
    atr = latest.get("atr_14", 0)
    if pd.isna(atr):
        atr = 0

    close_price = float(latest["close"])
    open_price = float(latest["open"])
    volume_on_date = int(latest["volume"])
    atr_pct_for_premium = (atr / close_price * 100) if close_price > 0 else 99.0
    premium = is_premium_tier(df, atr_pct_for_premium)
    consolidation_confirmed = had_prior_consolidation(df)

    trade_plan = calculate_trade_plan(close_price, float(atr))
    # Ensure trade_plan values are native Python floats
    trade_plan = {k: float(v) for k, v in trade_plan.items()}

    market_cap = fund_snapshot.market_cap if fund_snapshot else None
    if market_cap is None and stock.shares_outstanding and close_price:
        market_cap = int(stock.shares_outstanding * close_price)
    avg_vol_raw = latest.get("volume_sma_20", np.nan)
    avg_vol = int(avg_vol_raw) if not pd.isna(avg_vol_raw) else None

    signal = BuySignal(
        stock_id=stock.id,
        signal_date=signal_date,
        total_score=float(round(total_score, 1)),
        technical_score=float(round(tech_score, 1)),
        fundamental_score=float(round(fund_score, 1)),
        risk_level=classify_risk(market_cap, avg_vol, stock.board),
        market_cap_category=classify_market_cap(market_cap),
        confidence=classify_confidence(total_score),
        premium_tier=premium,
        pre_breakout_consolidation=consolidation_confirmed,
        close_price=close_price,
        open_price=open_price,
        volume_on_date=volume_on_date,
        avg_volume_20d=avg_vol,
        market_cap=market_cap,
        **trade_plan,
    )
    db.add(signal)
    db.flush()

    # Add strategy details
    for detail in tech_details + fund_details + bandar_details:
        db.add(SignalStrategyDetail(signal_id=signal.id, **detail))

    # Create tracking placeholders — use TRADING DAYS (skip Sat/Sun)
    for day in TRACKING_DAYS:
        target = nth_trading_day(signal_date, day)
        db.add(SignalTracking(
            signal_id=signal.id,
            tracking_day=day,
            target_date=target,
        ))

    return signal


def generate_all_signals(db: Session, signal_date: Optional[date] = None):
    """Generate signals for all active stocks."""
    if signal_date is None:
        signal_date = date.today()

    # Skip weekends and check if there's any trading data on this date
    if signal_date.weekday() >= 5:
        logger.info(f"Skipping signal generation for {signal_date} (weekend)")
        return 0, []

    trading_count = db.query(DailyPrice).filter(DailyPrice.date == signal_date).limit(1).first()
    if not trading_count:
        logger.info(f"Skipping signal generation for {signal_date} (no trading data / holiday)")
        return 0, []

    # IHSG regime is logged for context only — backtest shows no statistically
    # significant difference in win rate between bullish/bearish regimes.
    try:
        from app.utils.ihsg_regime import get_ihsg_regime
        _, regime, ihsg_close, ema50 = get_ihsg_regime()
        logger.info("IHSG regime: %s (%.0f vs EMA50 %.0f) — signals run regardless", regime, ihsg_close, ema50)
    except Exception:
        pass

    stocks = db.query(Stock).filter(Stock.is_active == True).all()
    signals_created = 0
    errors = []

    logger.info(f"Generating signals for {len(stocks)} stocks on {signal_date}")

    for stock in stocks:
        try:
            signal = generate_signal_for_stock(db, stock, signal_date)
            if signal:
                signals_created += 1
        except Exception as e:
            logger.error(f"Error generating signal for {stock.ticker}: {e}")
            errors.append(f"{stock.ticker}: {str(e)}")

    db.commit()
    logger.info(f"Signals created: {signals_created}, errors: {len(errors)}")
    return signals_created, errors
