"""Live/intraday price fetcher and signal scanner — v4 (always-on momentum).

4-layer architecture:
  Layer 0 — IHSG Context    : intraday IHSG change fetched once (no hard block)
  Layer 1 — Momentum        : change_pct + vol_ratio + relative strength → max 40 pts
  Layer 2 — Intraday Confirm: 5-min bars (intraday_prices)               → max 30 pts
  Layer 3 — Smart Money     : multi-day foreign_flows streak              → max 20 pts
  Layer 4 — Quality         : fundamental + EOD tech bonus                → max 10 pts

Fire condition: total >= 55 AND layer2 >= 5

v4: removed all hard IHSG gates. Signal scans EVERY market day — there are always
  stocks going +10-30% regardless of market direction. Relative strength vs IHSG
  baked into Layer 1 scoring naturally rewards outperformers. No hard blocks.
"""
import logging
import time
from datetime import date, datetime, timedelta, timezone
from typing import Optional

import numpy as np
import pandas as pd
import yfinance as yf
from sqlalchemy.orm import Session

from app.models.fundamental import FundamentalSnapshot
from app.models.live_signal import LiveSignalLog
from app.models.price import DailyPrice
from app.models.stock import Stock
from app.services.signal_engine import (
    calculate_trade_plan,
    classify_risk,
    load_prices_as_df,
    score_fundamental,
    score_technical,
)
from app.services.technical import calculate_all_indicators

logger = logging.getLogger(__name__)

BATCH_SIZE = 50
BATCH_DELAY = 1.5

# ── Thresholds ────────────────────────────────────────────────────────────────
LIVE_SCORE_THRESHOLD  = 55      # total score (0-100)
LIVE_INTRADAY_MIN     = 5       # layer 2 gate
LIVE_MIN_CHANGE_PCT   = 2.0     # minimum move (cuts weak 1% noise)
LIVE_MIN_REL_STRENGTH = 3.0     # must outperform IHSG by ≥3% (filters market-followers)
LIVE_MAX_VOL_RATIO    = 7.0     # vol > 7x = likely pump & dump
LIVE_ATR_MIN_PCT      = 1.0
LIVE_ATR_MAX_PCT      = 15.0
LIVE_MIN_VOLUME       = 100_000
LIVE_MIN_PRICE        = 10

# ── In-memory cache (metadata only) ──────────────────────────────────────────
_cache: dict = {
    "last_updated": None,
    "status": "idle",
    "scanned": 0,
    "candidates": 0,
    "error": None,
}


def get_live_cache() -> dict:
    return _cache


# ── Volume scaling ────────────────────────────────────────────────────────────
def _scale_intraday_volume(intraday_vol: int, as_of_utc: Optional[datetime] = None) -> int:
    """Scale partial intraday volume to estimated EOD volume.
    Market IDX: 09:00-16:15 WIB = 7.25 jam. Cap scale at 6x.

    as_of_utc: pass for backfill so scale uses the cutoff time, not wall clock.
    Without it (live scan), uses current Jakarta time.
    """
    from zoneinfo import ZoneInfo
    jakarta_tz = ZoneInfo("Asia/Jakarta")
    if as_of_utc is not None:
        as_of_aware = as_of_utc.replace(tzinfo=timezone.utc)
        t = as_of_aware.astimezone(jakarta_tz)
    else:
        t = datetime.now(jakarta_tz)
    hour_float = t.hour + t.minute / 60.0
    market_start, market_end = 9.0, 16.25
    elapsed = max(hour_float - market_start, 0.75)
    elapsed = min(elapsed, market_end - market_start)
    scale = min((market_end - market_start) / elapsed, 6.0)
    return int(intraday_vol * scale)


def classify_live_confidence(score: float) -> str:
    if score >= 75:
        return "strong"
    return "moderate"


# ── Layer 1: Momentum (replaces EOD technical) ────────────────────────────────
def _score_momentum(change_pct: float, vol_ratio: float, ihsg_change_pct: float = 0.0) -> float:
    """Today's price change + volume ratio + relative strength → 0-40 pts.

    Primary layer for live signals.
    change_pct:      (close - prev_close) / prev_close * 100
    vol_ratio:       scaled_intraday_vol / avg_vol_20
    ihsg_change_pct: IHSG today's change — used for relative strength bonus
    """
    # Price momentum (0-20)
    if change_pct >= 10:    price_pts = 20.0
    elif change_pct >= 7:   price_pts = 17.0
    elif change_pct >= 5:   price_pts = 14.0
    elif change_pct >= 3:   price_pts = 10.0
    elif change_pct >= 2:   price_pts = 7.0
    else:                   price_pts = 3.0   # >= 1%

    # Volume confirmation (0-12)
    if vol_ratio >= 5:      vol_pts = 12.0
    elif vol_ratio >= 3:    vol_pts = 9.0
    elif vol_ratio >= 2:    vol_pts = 6.0
    elif vol_ratio >= 1.5:  vol_pts = 4.0
    elif vol_ratio >= 1.0:  vol_pts = 2.0
    else:                   vol_pts = 0.0

    # Relative strength vs IHSG (0-8) — rewards stocks outperforming the market
    rel_strength = change_pct - ihsg_change_pct
    if rel_strength >= 10:  rs_pts = 8.0
    elif rel_strength >= 7: rs_pts = 6.0
    elif rel_strength >= 5: rs_pts = 4.0
    elif rel_strength >= 3: rs_pts = 2.0
    else:                   rs_pts = 0.0

    return float(price_pts + vol_pts + rs_pts)


# ── Layer 0: IHSG Regime Gate ─────────────────────────────────────────────────
def _get_ihsg_regime() -> tuple[bool, str, float, pd.Series]:
    """Check IHSG regime and return recent daily closes for relative strength.

    Returns (is_bullish, label, today_change_pct, close_series).
    Falls back to (True, 'unknown', 0.0, empty) on error.
    """
    try:
        # 6-month daily: EMA50 + historical daily changes for backfill
        df_daily = yf.download("^JKSE", period="6mo", interval="1d", progress=False, auto_adjust=True)
        if df_daily.empty:
            return True, "unknown", 0.0, pd.Series(dtype=float)
        close = df_daily["Close"].squeeze().dropna()
        if len(close) < 50:
            return True, "unknown", 0.0, close
        ema50 = float(close.ewm(span=50, adjust=False).mean().iloc[-1])
        prev_close_val = float(close.iloc[-1])  # yesterday's EOD close

        # Today's intraday change — fetch 5-min bars for real-time accuracy
        today_chg = 0.0
        try:
            df_intra = yf.download("^JKSE", period="1d", interval="5m", progress=False, auto_adjust=True)
            if not df_intra.empty:
                current = float(df_intra["Close"].squeeze().dropna().iloc[-1])
                today_chg = (current - prev_close_val) / prev_close_val * 100
            else:
                # Fall back to daily change (yesterday vs day before)
                today_chg = float((close.iloc[-1] - close.iloc[-2]) / close.iloc[-2] * 100) if len(close) >= 2 else 0.0
                current = prev_close_val
        except Exception:
            today_chg = float((close.iloc[-1] - close.iloc[-2]) / close.iloc[-2] * 100) if len(close) >= 2 else 0.0
            current = prev_close_val

        is_bullish = current > ema50
        label = "bullish" if is_bullish else "bearish"
        return is_bullish, label, today_chg, close
    except Exception as e:
        logger.warning(f"IHSG regime check failed: {e} — defaulting to bullish")
        return True, "unknown", 0.0, pd.Series(dtype=float)


# ── Layer 2: Intraday Confirmation ────────────────────────────────────────────
def _score_intraday(
    db: Session,
    stock_id: int,
    trading_date: date,
    cutoff_utc: datetime,
    avg_vol_20: float,
) -> int:
    """Score intraday confirmation from stored 5-min bars. Returns 0-30.

    Components:
      +10  Price broke yesterday's high before 10:30 WIB (UTC 03:30)
      +10  Volume 09:00-11:00 WIB (UTC 02:00-04:00) > 40% of avg_vol_20
      + 5  Intraday higher highs (30-min buckets)
      + 5  5-min MACD bullish crossover (min 30 bars)
    """
    from app.models.intraday_price import IntradayPrice

    day_start_utc   = datetime(trading_date.year, trading_date.month, trading_date.day, 2, 0, 0)
    early_end_utc   = datetime(trading_date.year, trading_date.month, trading_date.day, 3, 30, 0)  # 10:30 WIB
    two_hour_end    = datetime(trading_date.year, trading_date.month, trading_date.day, 4, 0, 0)   # 11:00 WIB
    actual_cutoff   = min(cutoff_utc, two_hour_end) if cutoff_utc else two_hour_end

    bars = (
        db.query(IntradayPrice)
        .filter(
            IntradayPrice.stock_id == stock_id,
            IntradayPrice.datetime_utc >= day_start_utc,
            IntradayPrice.datetime_utc <= actual_cutoff,
        )
        .order_by(IntradayPrice.datetime_utc.asc())
        .all()
    )

    if not bars:
        return 0

    score = 0

    # --- Component 1: price > previous trading day's high before 10:30 WIB ---
    try:
        prev_day_row = (
            db.query(DailyPrice)
            .filter(DailyPrice.stock_id == stock_id, DailyPrice.date < trading_date)
            .order_by(DailyPrice.date.desc())
            .first()
        )
        if prev_day_row and prev_day_row.high:
            early_bars = [b for b in bars if b.datetime_utc <= early_end_utc]
            if early_bars and max(b.close for b in early_bars) > float(prev_day_row.high):
                score += 10
    except Exception:
        pass

    # --- Component 2: volume 09:00-11:00 WIB > 25% of avg_vol_20 ---
    try:
        two_hr_bars = [b for b in bars if b.datetime_utc <= two_hour_end]
        if two_hr_bars and avg_vol_20 > 0:
            vol_2hr = sum(b.volume for b in two_hr_bars)
            if vol_2hr > 0.25 * avg_vol_20:
                score += 10
    except Exception:
        pass

    # --- Component 3: intraday higher highs (majority of 30-min buckets) ---
    try:
        market_start_utc = day_start_utc  # 09:00 WIB = UTC 02:00
        buckets: dict[int, float] = {}
        for b in bars:
            mins_since_open = int((b.datetime_utc - market_start_utc).total_seconds() / 60)
            bucket_idx = mins_since_open // 30
            buckets[bucket_idx] = max(buckets.get(bucket_idx, 0.0), b.high)
        if len(buckets) >= 2:
            highs = [buckets[k] for k in sorted(buckets.keys())]
            advances = sum(1 for i in range(len(highs) - 1) if highs[i + 1] > highs[i])
            if advances >= max(1, (len(highs) - 1) * 2 // 3):  # ≥ 2/3 of buckets advancing
                score += 5
    except Exception:
        pass

    # --- Component 4: 5-min MACD bullish crossover ---
    try:
        closes = pd.Series([b.close for b in bars])
        if len(closes) >= 30:
            ema12   = closes.ewm(span=12, adjust=False).mean()
            ema26   = closes.ewm(span=26, adjust=False).mean()
            macd    = ema12 - ema26
            signal  = macd.ewm(span=9, adjust=False).mean()
            if (len(macd) >= 2
                    and macd.iloc[-1] > signal.iloc[-1]
                    and macd.iloc[-2] <= signal.iloc[-2]):
                score += 5
    except Exception:
        pass

    return min(score, 30)


# ── Layer 3: Multi-day Smart Money ────────────────────────────────────────────
def _score_foreign_flow_multiday(
    db: Session,
    stock_id: int,
    as_of_date: date,
) -> int:
    """Multi-day foreign flow score (0-20).

    Streak scoring (consecutive days net_foreign > 0):
      1d = 2 pts,  2d = 5 pts,  3d = 10 pts,  5d+ = 15 pts
    Frequency ratio < 30% (institutional-only trading): +5 pts
    """
    from app.models.foreign_flow import ForeignFlow

    rows = (
        db.query(ForeignFlow)
        .filter(ForeignFlow.stock_id == stock_id, ForeignFlow.date <= as_of_date)
        .order_by(ForeignFlow.date.desc())
        .limit(10)
        .all()
    )

    if not rows:
        return 0

    score = 0

    # Streak
    streak = 0
    for r in rows:
        if r.net_foreign is not None and r.net_foreign > 0:
            streak += 1
        else:
            break
    if streak >= 5:
        score += 15
    elif streak >= 3:
        score += 10
    elif streak >= 2:
        score += 5
    elif streak >= 1:
        score += 2

    # Frequency ratio (institutional detection)
    try:
        today_row = rows[0]
        if today_row.frequency and today_row.frequency > 0:
            avg_freq = sum(r.frequency for r in rows if r.frequency) / len(rows)
            if avg_freq > 0:
                freq_ratio = today_row.frequency / avg_freq
                if freq_ratio < 0.30:
                    score += 5
                elif freq_ratio < 0.50:
                    score += 2
    except Exception:
        pass

    return min(score, 20)


# ── Today's OHLCV via yfinance ────────────────────────────────────────────────
def fetch_today_prices(
    tickers: list[str],
    ticker_to_id: dict[str, int] | None = None,
    db: Session | None = None,
) -> dict[str, dict]:
    """Fetch today's partial OHLCV for all tickers via yfinance (5-min interval).

    Returns {ticker: daily_aggregated_ohlcv} for scoring.
    If db and ticker_to_id are provided, also bulk-upserts 5-min bars
    into intraday_prices table (feeds the intraday chart).
    """
    from zoneinfo import ZoneInfo
    result = {}
    today_wib = datetime.now(ZoneInfo("Asia/Jakarta")).date()

    for i in range(0, len(tickers), BATCH_SIZE):
        batch = tickers[i:i + BATCH_SIZE]
        tickers_jk = [f"{t}.JK" for t in batch]
        ticker_str = " ".join(tickers_jk)

        try:
            data = yf.download(
                ticker_str,
                period="2d",
                interval="5m",
                threads=True,
                progress=False,
                group_by="ticker",
                auto_adjust=True,
            )

            if data.empty:
                if i + BATCH_SIZE < len(tickers):
                    time.sleep(BATCH_DELAY)
                continue

            intraday_rows: list[dict] = []

            for ticker in batch:
                yf_ticker = f"{ticker}.JK"
                try:
                    if len(batch) == 1:
                        td = data.copy()
                    else:
                        if yf_ticker not in data.columns.get_level_values(0):
                            continue
                        td = data[yf_ticker].copy()

                    td = td.dropna(subset=["Close"])
                    if td.empty:
                        continue

                    td.columns = [c.lower() for c in td.columns]

                    if td.index.tzinfo is not None:
                        td_wib = td.tz_convert("Asia/Jakarta")
                    else:
                        td_wib = td.tz_localize("UTC").tz_convert("Asia/Jakarta")

                    today_bars = td_wib[td_wib.index.date == today_wib]
                    if today_bars.empty:
                        continue

                    daily = {
                        "open":   float(today_bars["open"].iloc[0]),
                        "high":   float(today_bars["high"].max()),
                        "low":    float(today_bars["low"].min()),
                        "close":  float(today_bars["close"].iloc[-1]),
                        "volume": int(today_bars["volume"].sum()),
                    }
                    if daily["close"] <= 0:
                        continue
                    result[ticker] = daily

                    if db is not None and ticker_to_id is not None:
                        stock_id = ticker_to_id.get(ticker)
                        if stock_id:
                            for ts, row in today_bars.iterrows():
                                dt_utc = ts.astimezone(timezone.utc).replace(tzinfo=None)
                                intraday_rows.append({
                                    "stock_id":     stock_id,
                                    "datetime_utc": dt_utc,
                                    "open":   float(row["open"]),
                                    "high":   float(row["high"]),
                                    "low":    float(row["low"]),
                                    "close":  float(row["close"]),
                                    "volume": int(row["volume"]),
                                })
                except Exception:
                    continue

            if db is not None and intraday_rows:
                try:
                    from app.models.intraday_price import IntradayPrice
                    from sqlalchemy.dialects.postgresql import insert as pg_insert
                    stmt = pg_insert(IntradayPrice).values(intraday_rows)
                    stmt = stmt.on_conflict_do_nothing(index_elements=["stock_id", "datetime_utc"])
                    db.execute(stmt)
                    db.commit()
                except Exception as e:
                    logger.warning(f"Intraday upsert failed (batch {i // BATCH_SIZE + 1}): {e}")
                    try:
                        db.rollback()
                    except Exception:
                        pass

        except Exception as e:
            logger.warning(f"Batch download failed (batch {i // BATCH_SIZE + 1}): {e}")

        if i + BATCH_SIZE < len(tickers):
            time.sleep(BATCH_DELAY)

    return result


# ── Get previous close from DB ────────────────────────────────────────────────
def get_prev_closes(db: Session, stock_ids: list[int], today: date) -> dict[int, float]:
    """Get the last closing price before today for each stock_id."""
    yesterday = today - timedelta(days=1)
    from sqlalchemy import func as sa_func
    from app.models.price import DailyPrice as DP

    max_date_sq = (
        db.query(DP.stock_id, sa_func.max(DP.date).label("max_date"))
        .filter(DP.stock_id.in_(stock_ids), DP.date <= yesterday)
        .group_by(DP.stock_id)
        .subquery()
    )
    rows = (
        db.query(DP.stock_id, DP.close)
        .join(max_date_sq, (DP.stock_id == max_date_sq.c.stock_id) & (DP.date == max_date_sq.c.max_date))
        .all()
    )
    return {row[0]: row[1] for row in rows}


# ── Score one candidate (4-layer) ─────────────────────────────────────────────
def _score_stock_live(
    db: Session,
    stock: Stock,
    live_quote: dict,
    prev_close: float,
    today: date,
    ihsg_regime: str = "bullish",
    ihsg_change_pct: float = 0.0,
    intraday_cutoff_utc: datetime | None = None,
) -> Optional[dict]:
    """4-layer live signal scoring. Returns signal dict or None."""
    close = live_quote["close"]
    if close <= 0 or prev_close <= 0:
        return None

    change_pct = (close - prev_close) / prev_close * 100
    if change_pct < LIVE_MIN_CHANGE_PCT:
        return None
    # Must outperform IHSG by minimum margin — filters stocks just riding the market
    if change_pct - ihsg_change_pct < LIVE_MIN_REL_STRENGTH:
        return None
    if close < LIVE_MIN_PRICE:
        return None
    if live_quote["volume"] < LIVE_MIN_VOLUME:
        return None

    yesterday = today - timedelta(days=1)
    df = load_prices_as_df(db, stock.id, limit=300, as_of_date=yesterday)
    if len(df) < 50:
        return None

    avg_vol_20 = df["volume"].tail(20).mean()
    if avg_vol_20 < 200_000:  # filter out very illiquid micro-caps
        return None

    cutoff_utc = intraday_cutoff_utc or datetime.utcnow()
    scaled_volume = _scale_intraday_volume(live_quote["volume"], as_of_utc=cutoff_utc)
    vol_ratio = scaled_volume / avg_vol_20
    if vol_ratio > LIVE_MAX_VOL_RATIO:
        return None

    # Append today's live candle
    live_row = pd.DataFrame([{
        "open":   live_quote["open"],
        "high":   live_quote["high"],
        "low":    live_quote["low"],
        "close":  close,
        "volume": live_quote["volume"],
    }], index=pd.DatetimeIndex([pd.Timestamp(today)]))
    df = pd.concat([df, live_row])

    try:
        df = calculate_all_indicators(df)
    except Exception:
        return None

    latest = df.iloc[-1]
    atr = latest.get("atr_14", np.nan)
    atr_val = float(atr) if not pd.isna(atr) else 0.0
    atr_pct = atr_val / close * 100 if atr_val > 0 else 0.0
    if atr_pct < LIVE_ATR_MIN_PCT or atr_pct > LIVE_ATR_MAX_PCT:
        return None

    # Layer 1: momentum — change_pct + vol_ratio + relative strength vs IHSG (0-40)
    layer1 = _score_momentum(change_pct, vol_ratio, ihsg_change_pct)

    # Layer 2: intraday price-action confirmation (0-30)
    layer2 = _score_intraday(db, stock.id, today, cutoff_utc, float(avg_vol_20))

    # Layer 3: smart money — Stockbit broker data (preferred) → foreign flow fallback (0-20)
    try:
        from app.services.stockbit_fetcher import score_broker_accumulation_stockbit
        layer3, _broker_reason = score_broker_accumulation_stockbit(
            db, stock.id, stock.ticker, yesterday
        )
        if layer3 == 0:
            # No Stockbit data yet — fall back to multi-day foreign flow from IDX
            layer3 = _score_foreign_flow_multiday(db, stock.id, yesterday)
    except Exception:
        layer3 = _score_foreign_flow_multiday(db, stock.id, yesterday)

    # Layer 4: quality — fundamental (0-7) + EOD tech bonus (0-3) = 0-10
    fund_snapshot = (
        db.query(FundamentalSnapshot)
        .filter(FundamentalSnapshot.stock_id == stock.id)
        .order_by(FundamentalSnapshot.date.desc())
        .first()
    )
    raw_fund, _fund_details = score_fundamental(fund_snapshot)
    fund_pts = max(0.0, min(float(raw_fund), 40.0)) / 40.0 * 7.0
    raw_tech, _tech_details = score_technical(df)
    tech_pts = max(0.0, min(float(raw_tech), 90.0)) / 90.0 * 3.0
    layer4 = fund_pts + tech_pts

    total_score = layer1 + layer2 + layer3 + layer4

    # Fire condition: total >= 60 AND intraday confirmation >= 5
    if total_score < LIVE_SCORE_THRESHOLD or layer2 < LIVE_INTRADAY_MIN:
        return None

    trade_plan = calculate_trade_plan(float(close), atr_val)

    market_cap = None
    if fund_snapshot and fund_snapshot.market_cap:
        market_cap = fund_snapshot.market_cap
    elif stock.shares_outstanding:
        market_cap = int(stock.shares_outstanding * close)

    avg_vol_raw = latest.get("volume_sma_20", np.nan)
    avg_vol = int(avg_vol_raw) if not pd.isna(avg_vol_raw) else int(avg_vol_20)

    return {
        "ticker":            stock.ticker,
        "name":              stock.name,
        "sector":            stock.sector.name if stock.sector else "",
        "total_score":       round(total_score, 2),
        "technical_score":   round(layer1, 2),
        "fundamental_score": round(layer4, 2),
        "score_intraday":    round(layer2, 2),
        "score_smart_money": round(layer3, 2),
        "ihsg_regime":       ihsg_regime,
        "confidence":        classify_live_confidence(total_score),
        "risk_level":        classify_risk(market_cap, avg_vol, stock.board),
        "close":             float(close),
        "change_pct":        round(change_pct, 2),
        "volume":            int(live_quote["volume"]),
        "entry":             trade_plan["entry_price"],
        "stop_loss":         trade_plan["stop_loss"],
        "target_1":          trade_plan["target_1"],
        "target_2":          trade_plan["target_2"],
        "market_cap":        market_cap,
        "scanned_at":        datetime.now().isoformat(),
    }


# ── Main scan ─────────────────────────────────────────────────────────────────
def run_live_scan(db: Session) -> int:
    """Full live signal scan pipeline (4-layer scoring)."""
    global _cache
    _cache["status"] = "scanning"
    _cache["error"] = None

    today = datetime.now().date()

    # Fetch IHSG context once — used for relative strength scoring (no hard blocks)
    try:
        ihsg_bullish, ihsg_regime, ihsg_change_pct, _ = _get_ihsg_regime()
    except Exception:
        ihsg_bullish, ihsg_regime, ihsg_change_pct = True, "unknown", 0.0

    # Only scan stocks with recent price data — auto-excludes delisted/suspended
    active_cutoff = date.today() - timedelta(days=7)
    stocks = (
        db.query(Stock)
        .filter(
            Stock.is_active == True,
            Stock.last_price_date >= active_cutoff,  # skip if no price in 7 days
        )
        .all()
    )
    ticker_to_stock = {s.ticker: s for s in stocks}
    ticker_to_id = {s.ticker: s.id for s in stocks}
    tickers = list(ticker_to_stock.keys())

    logger.info(
        f"Live scan: IHSG={ihsg_regime} today={ihsg_change_pct:+.1f}% "
        f"threshold={LIVE_SCORE_THRESHOLD} | scanning {len(tickers)} stocks"
    )

    quotes = fetch_today_prices(tickers, ticker_to_id=ticker_to_id, db=db)
    _cache["scanned"] = len(quotes)

    stock_ids = [ticker_to_stock[t].id for t in quotes.keys() if t in ticker_to_stock]
    prev_closes = get_prev_closes(db, stock_ids, today)

    candidates = []
    for ticker, quote in quotes.items():
        stock = ticker_to_stock.get(ticker)
        if not stock:
            continue
        prev_close = prev_closes.get(stock.id, 0)
        if prev_close <= 0:
            continue
        change_pct = (quote["close"] - prev_close) / prev_close * 100
        if (change_pct >= LIVE_MIN_CHANGE_PCT
                and quote["volume"] >= LIVE_MIN_VOLUME
                and quote["close"] >= LIVE_MIN_PRICE):
            candidates.append((ticker, quote, prev_close, change_pct))

    _cache["candidates"] = len(candidates)
    candidates.sort(key=lambda x: -x[3])

    intraday_cutoff_utc = datetime.utcnow()
    signals = []
    for ticker, quote, prev_close, _ in candidates:
        stock = ticker_to_stock.get(ticker)
        if not stock:
            continue
        try:
            sig = _score_stock_live(
                db, stock, quote, prev_close, today,
                ihsg_regime=ihsg_regime,
                ihsg_change_pct=ihsg_change_pct,
                intraday_cutoff_utc=intraday_cutoff_utc,
            )
            if sig:
                signals.append(sig)
        except Exception as e:
            logger.debug(f"Live score failed for {ticker}: {e}")

    signals.sort(key=lambda s: -s["total_score"])

    scanned_at = datetime.now()
    new_signals = _save_signals_to_db(db, signals, ticker_to_stock, scanned_at, today)

    _cache["last_updated"] = scanned_at.isoformat()
    _cache["status"] = "done"
    _cache["new_signals"] = new_signals

    logger.info(
        f"Live scan: {len(signals)} signals ({len(new_signals)} new) "
        f"from {len(candidates)} candidates | threshold={LIVE_SCORE_THRESHOLD}"
    )
    return len(signals)


def _save_signals_to_db(
    db: Session,
    signals: list[dict],
    ticker_to_stock: dict,
    scanned_at: datetime,
    today,
) -> list[dict]:
    """Persist signals to live_signal_logs. Returns NEW signals (first today)."""
    if not signals:
        return []

    today_start = datetime.combine(today, datetime.min.time())
    today_end   = datetime.combine(today + timedelta(days=1), datetime.min.time())
    existing_tickers: set[str] = set(
        row[0] for row in
        db.query(LiveSignalLog.ticker)
        .filter(LiveSignalLog.scanned_at >= today_start, LiveSignalLog.scanned_at < today_end)
        .distinct()
        .all()
    )

    new_signals = []
    for sig in signals:
        stock = ticker_to_stock.get(sig["ticker"])
        if not stock:
            continue
        is_new = sig["ticker"] not in existing_tickers
        if is_new:
            new_signals.append(sig)

        log = LiveSignalLog(
            stock_id         = stock.id,
            ticker           = sig["ticker"],
            scanned_at       = scanned_at,
            total_score      = sig["total_score"],
            technical_score  = sig["technical_score"],
            fundamental_score= sig["fundamental_score"],
            score_intraday   = sig.get("score_intraday"),
            score_smart_money= sig.get("score_smart_money"),
            ihsg_regime      = sig.get("ihsg_regime"),
            confidence       = sig["confidence"],
            risk_level       = sig["risk_level"],
            close            = sig["close"],
            change_pct       = sig["change_pct"],
            volume           = sig["volume"],
            entry            = sig["entry"],
            stop_loss        = sig["stop_loss"],
            target_1         = sig["target_1"],
            target_2         = sig.get("target_2"),
            is_new           = is_new,
        )
        db.add(log)

    try:
        db.commit()
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to save live signals: {e}")

    return new_signals


# ── Read from DB ──────────────────────────────────────────────────────────────
def get_live_signals_from_db(db: Session) -> list[dict]:
    """Get most recent scan's signals from DB."""
    from app.models.stock import Sector
    from zoneinfo import ZoneInfo

    today = datetime.now(ZoneInfo("Asia/Jakarta")).date()
    today_start = datetime.combine(today, datetime.min.time())
    today_end   = datetime.combine(today + timedelta(days=1), datetime.min.time())

    latest_scan = (
        db.query(LiveSignalLog.scanned_at)
        .filter(LiveSignalLog.scanned_at >= today_start, LiveSignalLog.scanned_at < today_end)
        .order_by(LiveSignalLog.scanned_at.desc())
        .limit(1)
        .scalar()
    )
    if not latest_scan:
        return []

    rows = (
        db.query(LiveSignalLog, Stock, Sector)
        .join(Stock, LiveSignalLog.stock_id == Stock.id)
        .join(Sector, Stock.sector_id == Sector.id)
        .filter(LiveSignalLog.scanned_at == latest_scan)
        .order_by(LiveSignalLog.total_score.desc())
        .all()
    )

    return [
        {
            "ticker":            log.ticker,
            "name":              stock.name,
            "sector":            sector.name,
            "total_score":       log.total_score,
            "technical_score":   log.technical_score,
            "fundamental_score": log.fundamental_score,
            "score_intraday":    log.score_intraday,
            "score_smart_money": log.score_smart_money,
            "ihsg_regime":       log.ihsg_regime,
            "confidence":        log.confidence,
            "risk_level":        log.risk_level or "medium",
            "close":             log.close,
            "change_pct":        log.change_pct,
            "volume":            log.volume,
            "entry":             log.entry,
            "stop_loss":         log.stop_loss,
            "target_1":          log.target_1,
            "target_2":          log.target_2,
            "scanned_at":        log.scanned_at.isoformat(),
        }
        for log, stock, sector in rows
    ]


def get_live_history(db: Session, date_filter=None) -> list[dict]:
    """Get live signal history for a given date."""
    from zoneinfo import ZoneInfo

    today = date_filter or datetime.now(ZoneInfo("Asia/Jakarta")).date()
    today_start = datetime.combine(today, datetime.min.time())
    today_end   = datetime.combine(today + timedelta(days=1), datetime.min.time())

    rows = (
        db.query(LiveSignalLog, Stock)
        .join(Stock, LiveSignalLog.stock_id == Stock.id)
        .filter(LiveSignalLog.scanned_at >= today_start, LiveSignalLog.scanned_at < today_end)
        .order_by(LiveSignalLog.scanned_at.asc(), LiveSignalLog.total_score.desc())
        .all()
    )

    return [
        {
            "id":               r.id,
            "ticker":           r.ticker,
            "name":             stock.name,
            "scanned_at":       r.scanned_at.isoformat(),
            "total_score":      r.total_score,
            "score_intraday":   r.score_intraday,
            "score_smart_money":r.score_smart_money,
            "ihsg_regime":      r.ihsg_regime,
            "confidence":       r.confidence,
            "close":            r.close,
            "change_pct":       r.change_pct,
            "volume":           r.volume,
            "entry":            r.entry,
            "stop_loss":        r.stop_loss,
            "target_1":         r.target_1,
            "target_2":         r.target_2,
            "is_new":           r.is_new,
        }
        for r, stock in rows
    ]


# ── Backfill ──────────────────────────────────────────────────────────────────
def backfill_live_signals(db: Session, days: int = 30) -> int:
    """Backfill live_signal_logs for last N trading days using stored data.

    Uses intraday_prices (stored 5-min bars, 60-day retention) + daily_prices.
    Snapshot time: 11:00 WIB = UTC 04:00 for each day.
    Does NOT call yfinance for stocks — uses DB only.

    Returns total signals saved.
    """
    from app.utils.market_calendar import is_trading_day
    from app.models.intraday_price import IntradayPrice
    from sqlalchemy import func as sa_func, text

    logger.info(f"Backfill live signals: clearing table and regenerating last {days} trading days")

    # Step 1: Clear existing
    db.execute(text("TRUNCATE live_signal_logs RESTART IDENTITY"))
    db.commit()

    # Step 2: Collect last N trading days (excluding today)
    trading_days = []
    d = date.today() - timedelta(days=1)
    while len(trading_days) < days:
        if is_trading_day(d):
            trading_days.append(d)
        d -= timedelta(days=1)
    trading_days.reverse()  # chronological

    # Step 3: Build IHSG daily change map from yfinance (one fetch for all days)
    ihsg_change_map: dict[date, float] = {}
    try:
        _, _, _, ihsg_close = _get_ihsg_regime()
        if not ihsg_close.empty and len(ihsg_close) >= 2:
            ihsg_close.index = pd.to_datetime(ihsg_close.index).normalize()
            for i in range(1, len(ihsg_close)):
                d_idx = ihsg_close.index[i].date()
                chg = float((ihsg_close.iloc[i] - ihsg_close.iloc[i - 1]) / ihsg_close.iloc[i - 1] * 100)
                ihsg_change_map[d_idx] = chg
    except Exception as e:
        logger.warning(f"Failed to build IHSG change map: {e}")

    stocks = db.query(Stock).filter(Stock.is_active == True).all()
    ticker_to_stock = {s.ticker: s for s in stocks}

    total_saved = 0

    for trading_day in trading_days:
        day_start_utc = datetime(trading_day.year, trading_day.month, trading_day.day, 2, 0, 0)
        snapshot_utc  = datetime(trading_day.year, trading_day.month, trading_day.day, 4, 0, 0)
        scanned_at    = datetime(trading_day.year, trading_day.month, trading_day.day, 11, 0, 0)

        # Get last close per stock at snapshot time
        last_dt_sq = (
            db.query(
                IntradayPrice.stock_id,
                sa_func.max(IntradayPrice.datetime_utc).label("last_dt"),
            )
            .filter(
                IntradayPrice.datetime_utc >= day_start_utc,
                IntradayPrice.datetime_utc <= snapshot_utc,
            )
            .group_by(IntradayPrice.stock_id)
            .subquery()
        )
        close_rows = (
            db.query(IntradayPrice.stock_id, IntradayPrice.close, IntradayPrice.high)
            .join(last_dt_sq,
                  (IntradayPrice.stock_id == last_dt_sq.c.stock_id) &
                  (IntradayPrice.datetime_utc == last_dt_sq.c.last_dt))
            .all()
        )

        # Volume aggregation per stock for the snapshot window
        vol_rows = (
            db.query(
                IntradayPrice.stock_id,
                sa_func.sum(IntradayPrice.volume).label("vol"),
                sa_func.max(IntradayPrice.high).label("high"),
                sa_func.min(IntradayPrice.low).label("low"),
            )
            .filter(
                IntradayPrice.datetime_utc >= day_start_utc,
                IntradayPrice.datetime_utc <= snapshot_utc,
            )
            .group_by(IntradayPrice.stock_id)
            .all()
        )

        vol_map  = {r.stock_id: (int(r.vol or 0), float(r.high or 0), float(r.low or 0)) for r in vol_rows}
        close_map= {r.stock_id: float(r.close) for r in close_rows}

        stock_ids = list(close_map.keys())
        if not stock_ids:
            logger.debug(f"Backfill {trading_day}: no intraday data found")
            continue

        prev_closes = get_prev_closes(db, stock_ids, trading_day)

        signals = []
        for stock in stocks:
            sid = stock.id
            if sid not in close_map or sid not in prev_closes:
                continue
            close = close_map[sid]
            prev_close = prev_closes.get(sid, 0)
            if close <= 0 or prev_close <= 0:
                continue

            vol, high, low = vol_map.get(sid, (0, close, close))

            # Build minimal live_quote for scoring
            first_bar = (
                db.query(IntradayPrice.open)
                .filter(
                    IntradayPrice.stock_id == sid,
                    IntradayPrice.datetime_utc >= day_start_utc,
                    IntradayPrice.datetime_utc <= snapshot_utc,
                )
                .order_by(IntradayPrice.datetime_utc.asc())
                .limit(1)
                .scalar()
            )
            live_quote = {
                "open":   float(first_bar) if first_bar else close,
                "high":   high,
                "low":    low,
                "close":  close,
                "volume": vol,
            }

            ihsg_chg = ihsg_change_map.get(trading_day, 0.0)
            try:
                sig = _score_stock_live(
                    db, stock, live_quote, prev_close, trading_day,
                    ihsg_regime="backfill",
                    ihsg_change_pct=ihsg_chg,
                    intraday_cutoff_utc=snapshot_utc,
                )
                if sig:
                    signals.append(sig)
            except Exception as e:
                logger.debug(f"Backfill score failed {stock.ticker} {trading_day}: {e}")

        signals.sort(key=lambda s: -s["total_score"])
        saved = _save_signals_to_db(db, signals, ticker_to_stock, scanned_at, trading_day)
        total_saved += len(signals)
        logger.info(f"Backfill {trading_day}: {len(signals)} signals saved")

    logger.info(f"Backfill complete: {total_saved} total signals across {len(trading_days)} days")
    return total_saved
