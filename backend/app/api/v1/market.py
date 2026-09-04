"""Market condition endpoint — IHSG trend assessment + breadth + CA calendar."""
import time
import logging
from datetime import datetime, date, timedelta
from typing import Optional

import numpy as np
import pandas as pd
import yfinance as yf
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import text, func

from app.api.deps import get_db
from app.models.foreign_flow import ForeignFlow
from app.models.market_news import MarketNews
from app.models.price import DailyPrice

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/market", tags=["market"])

_cache: dict = {}
CACHE_TTL = 1800  # 30 minutes


def _ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()


@router.get("/condition")
def get_market_condition():
    """Return IHSG market condition for TP/SL recommendation."""
    now = time.time()
    if "data" in _cache and now - _cache.get("ts", 0) < CACHE_TTL:
        return _cache["data"]

    try:
        df = yf.download("^JKSE", period="6mo", interval="1d", progress=False, auto_adjust=True)
        if df.empty or len(df) < 30:
            raise ValueError("Not enough JKSE data")

        close = df["Close"].squeeze().dropna()
        ema20 = _ema(close, 20).iloc[-1]
        ema50 = _ema(close, 50).iloc[-1]
        ema200 = _ema(close, 200).iloc[-1] if len(close) >= 200 else None
        current = float(close.iloc[-1])
        prev_20d = float(close.iloc[-21]) if len(close) > 20 else float(close.iloc[0])
        prev_5d = float(close.iloc[-6]) if len(close) > 5 else float(close.iloc[0])
        prev_60d = float(close.iloc[-61]) if len(close) > 60 else float(close.iloc[0])

        chg_5d = (current - prev_5d) / prev_5d * 100
        chg_20d = (current - prev_20d) / prev_20d * 100
        chg_60d = (current - prev_60d) / prev_60d * 100

        above_ema20 = current > float(ema20)
        above_ema50 = current > float(ema50)
        above_ema200 = current > float(ema200) if ema200 else None

        # ATR for market volatility — use True Range (H-L, H-prev_close, L-prev_close)
        high_s = df["High"].squeeze().dropna()
        low_s = df["Low"].squeeze().dropna()
        close_s_shifted = close.shift(1)
        tr = pd.concat([
            high_s - low_s,
            (high_s - close_s_shifted).abs(),
            (low_s - close_s_shifted).abs(),
        ], axis=1).max(axis=1).dropna().tail(14)
        market_atr_pct = float(tr.mean() / current * 100)

        # Peak from last 3 months
        recent_high = float(close.tail(60).max())
        drawdown_from_peak = (current - recent_high) / recent_high * 100

        # Classification
        if above_ema20 and above_ema50 and chg_20d > 0:
            condition = "bull"
            condition_id = "bull"
            label = "Uptrend (Bull)"
            color = "green"
            tp_mult = 1.3       # TP +30% instead of +20%
            sl_mult = 1.0       # SL -10% standard
            hold_days = "5-7"
            advice = (
                "Market sedang uptrend. Saham breakout lebih mudah melanjutkan kenaikan. "
                "TP bisa dinaikkan, hold lebih lama."
            )
        elif above_ema20 and above_ema50 and chg_20d <= 0:
            condition = "sideways_high"
            condition_id = "sideways"
            label = "Sideways (di atas EMA50)"
            color = "yellow"
            tp_mult = 1.0
            sl_mult = 1.0
            hold_days = "3-5"
            advice = (
                "Market sideways di zona atas. Peluang masih ada tapi butuh selektif. "
                "Stick ke target awal."
            )
        elif above_ema20 and not above_ema50:
            condition = "sideways_low"
            condition_id = "sideways"
            label = "Sideways (antara EMA20-EMA50)"
            color = "yellow"
            tp_mult = 0.85
            sl_mult = 0.9
            hold_days = "3-5"
            advice = (
                "Market sideways, IHSG di antara EMA20 dan EMA50. "
                "Pertimbangkan take profit lebih awal di TP1."
            )
        elif not above_ema20 and chg_20d > -5:
            condition = "correction"
            condition_id = "bear"
            label = "Koreksi Ringan"
            color = "orange"
            tp_mult = 0.75
            sl_mult = 0.8
            hold_days = "3"
            advice = (
                "Market sedang koreksi ringan. Saham breakout berisiko balik lebih cepat. "
                "Ambil profit lebih awal, SL diperketat."
            )
        else:
            condition = "bear"
            condition_id = "bear"
            label = "Downtrend (Bear)"
            color = "red"
            tp_mult = 0.6
            sl_mult = 0.7
            hold_days = "1-3"
            advice = (
                "Market downtrend. Risiko tinggi. Hanya masuk dengan konfirmasi kuat. "
                "Prioritaskan protect capital — SL ketat, TP cepat."
            )

        result = {
            "condition": condition,
            "condition_id": condition_id,
            "label": label,
            "color": color,
            "ihsg": round(current, 0),
            "ema20": round(float(ema20), 0),
            "ema50": round(float(ema50), 0),
            "ema200": round(float(ema200), 0) if ema200 else None,
            "chg_5d": round(chg_5d, 2),
            "chg_20d": round(chg_20d, 2),
            "chg_60d": round(chg_60d, 2),
            "market_atr_pct": round(market_atr_pct, 2),
            "drawdown_from_peak": round(drawdown_from_peak, 2),
            "above_ema20": above_ema20,
            "above_ema50": above_ema50,
            "above_ema200": above_ema200,
            "tp_mult": tp_mult,
            "sl_mult": sl_mult,
            "hold_days": hold_days,
            "advice": advice,
            "as_of": datetime.utcnow().isoformat(),
        }
        _cache["data"] = result
        _cache["ts"] = now
        return result

    except Exception as e:
        logger.error(f"Market condition error: {e}")
        # Fallback neutral
        return {
            "condition": "unknown",
            "condition_id": "sideways",
            "label": "Data tidak tersedia",
            "color": "gray",
            "ihsg": None,
            "chg_5d": None, "chg_20d": None, "chg_60d": None,
            "tp_mult": 1.0, "sl_mult": 1.0, "hold_days": "5",
            "advice": "Tidak bisa mengambil data IHSG. Gunakan target standar.",
            "as_of": datetime.utcnow().isoformat(),
        }


@router.get("/breadth")
def get_market_breadth(
    days: int = Query(90, ge=5, le=365),
    db: Session = Depends(get_db),
):
    """IHSG OHLCV series + daily advance/decline/unchanged counts."""

    # ── Breadth from daily_prices ──────────────────────────────────────────
    # Need extra days so LAG() has prev_close for the first day we display
    cutoff = (date.today() - timedelta(days=days + 20)).isoformat()
    sql = text("""
        SELECT sub.date,
            SUM(CASE WHEN sub.close > sub.prev_close THEN 1 ELSE 0 END) AS advance,
            SUM(CASE WHEN sub.close < sub.prev_close THEN 1 ELSE 0 END) AS decline,
            SUM(CASE WHEN sub.close = sub.prev_close THEN 1 ELSE 0 END) AS unchanged,
            COUNT(sub.prev_close) AS total
        FROM (
            SELECT date, close,
                LAG(close) OVER (PARTITION BY stock_id ORDER BY date) AS prev_close
            FROM daily_prices
            WHERE date >= :cutoff
        ) sub
        WHERE sub.prev_close IS NOT NULL
        GROUP BY sub.date
        ORDER BY sub.date DESC
        LIMIT :days
    """)
    rows = db.execute(sql, {"cutoff": cutoff, "days": days}).fetchall()
    breadth = []
    breadth_dates = set()
    for r in rows:
        adv = int(r.advance)
        dec = int(r.decline)
        unc = int(r.unchanged)
        tot = int(r.total)
        d_str = r.date if isinstance(r.date, str) else r.date.isoformat() if hasattr(r.date, "isoformat") else str(r.date)
        breadth_dates.add(d_str)
        breadth.append({
            "date": d_str,
            "advance": adv,
            "decline": dec,
            "unchanged": unc,
            "total": tot,
            "ad_ratio": round(adv / dec, 2) if dec > 0 else None,
        })
    breadth.reverse()  # chronological

    # ── Supplement with idx_daily_summary for dates not in daily_prices ──────
    # idx_daily_summary is fetched at 17:00 WIB daily — has today's data
    # before daily_prices (yfinance) which only arrives next morning at 00:30
    try:
        from app.models.idx_daily_summary import IdxDailySummary
        from sqlalchemy import func as sqlfunc
        idx_latest = db.query(sqlfunc.max(IdxDailySummary.date)).scalar()
        if idx_latest:
            idx_latest_str = idx_latest.isoformat() if hasattr(idx_latest, "isoformat") else str(idx_latest)
            if idx_latest_str not in breadth_dates:
                idx_sql = text("""
                    SELECT
                        SUM(CASE WHEN change_pct > 0 THEN 1 ELSE 0 END) AS advance,
                        SUM(CASE WHEN change_pct < 0 THEN 1 ELSE 0 END) AS decline,
                        SUM(CASE WHEN change_pct = 0 THEN 1 ELSE 0 END) AS unchanged,
                        COUNT(*) AS total
                    FROM idx_daily_summary
                    WHERE date = :d AND change_pct IS NOT NULL
                """)
                ir = db.execute(idx_sql, {"d": idx_latest}).fetchone()
                if ir and ir.total and int(ir.total) > 0:
                    adv = int(ir.advance or 0)
                    dec = int(ir.decline or 0)
                    unc = int(ir.unchanged or 0)
                    tot = int(ir.total)
                    breadth.append({
                        "date": idx_latest_str,
                        "advance": adv,
                        "decline": dec,
                        "unchanged": unc,
                        "total": tot,
                        "ad_ratio": round(adv / dec, 2) if dec > 0 else None,
                    })
    except Exception as e:
        logger.warning(f"idx_daily_summary breadth supplement failed: {e}")

    # ── IHSG OHLCV from yfinance ───────────────────────────────────────────
    ihsg = []
    try:
        period_str = "1y" if days >= 300 else "6mo" if days >= 150 else "3mo" if days >= 60 else "1mo"
        df = yf.download("^JKSE", period=period_str, interval="1d", progress=False, auto_adjust=True)
        if not df.empty:
            close_s = df["Close"].squeeze().dropna().tail(days)
            open_s = df["Open"].squeeze().dropna()
            high_s = df["High"].squeeze().dropna()
            low_s = df["Low"].squeeze().dropna()
            vol_s = df["Volume"].squeeze().dropna()
            for dt in close_s.index:
                ihsg.append({
                    "date": dt.strftime("%Y-%m-%d"),
                    "open": round(float(open_s.get(dt, close_s[dt])), 0),
                    "high": round(float(high_s.get(dt, close_s[dt])), 0),
                    "low": round(float(low_s.get(dt, close_s[dt])), 0),
                    "close": round(float(close_s[dt]), 0),
                    "volume": int(vol_s.get(dt, 0)),
                })
    except Exception as e:
        logger.error(f"IHSG breadth data error: {e}")

    return {"breadth": breadth, "ihsg": ihsg, "days": days}


# ── CA Calendar ────────────────────────────────────────────────────────────
@router.get("/calendar")
def get_ca_calendar(
    days_back: int = Query(7, ge=0, le=30),
    days_ahead: int = Query(60, ge=1, le=180),
    ca_type: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """Return upcoming and recent corporate action events grouped by date."""
    from app.models.corporate_action import CorporateActionEvent
    from collections import defaultdict

    today = date.today()
    start = today - timedelta(days=days_back)
    end = today + timedelta(days=days_ahead)

    query = (
        db.query(CorporateActionEvent)
        .filter(
            CorporateActionEvent.event_date >= start,
            CorporateActionEvent.event_date <= end,
        )
        .order_by(CorporateActionEvent.event_date.asc(), CorporateActionEvent.ticker.asc())
    )
    if ca_type:
        query = query.filter(CorporateActionEvent.ca_type_raw == ca_type)

    events = query.all()

    by_date: dict = defaultdict(list)
    for e in events:
        by_date[e.event_date.isoformat()].append({
            "id": e.id,
            "ticker": e.ticker,
            "ca_type": e.ca_type,
            "ca_type_raw": e.ca_type_raw,
            "color": e.color,
            "ratio": e.ratio,
            "detail": e.detail,
            "amount": e.amount,
            "source": e.source,
        })

    dates_result = []
    for date_str in sorted(by_date.keys()):
        dates_result.append({
            "date": date_str,
            "is_today": date_str == today.isoformat(),
            "is_past": date_str < today.isoformat(),
            "events": by_date[date_str],
        })

    # Summary counts for upcoming events (today + future)
    upcoming = [e for d in dates_result if not d["is_past"] for e in d["events"]]
    type_counts: dict[str, int] = {}
    for e in upcoming:
        type_counts[e["ca_type"]] = type_counts.get(e["ca_type"], 0) + 1

    return {
        "today": today.isoformat(),
        "days_back": days_back,
        "days_ahead": days_ahead,
        "total_events": len(events),
        "upcoming_count": len(upcoming),
        "type_counts": type_counts,
        "dates": dates_result,
    }


# ── 52-Week High / Low Breadth ─────────────────────────────────────────────
_bd_cache: dict = {}
_BD_CACHE_TTL = 1800  # 30 minutes


@router.get("/breadth-detail")
def get_market_breadth_detail(
    days: int = Query(default=90, ge=7, le=365),
    db: Session = Depends(get_db),
):
    """Count of stocks making 52-week (252-day) new high or new low per trading day."""
    cache_key = f"bd_{days}"
    now = time.time()
    if cache_key in _bd_cache and now - _bd_cache[cache_key].get("ts", 0) < _BD_CACHE_TTL:
        return _bd_cache[cache_key]["data"]

    cutoff = (date.today() - timedelta(days=days)).isoformat()
    history_cutoff = (date.today() - timedelta(days=days + 365)).isoformat()

    sql = text("""
        WITH windowed AS (
            SELECT stock_id, date, close,
                MAX(close) OVER (
                    PARTITION BY stock_id ORDER BY date
                    ROWS BETWEEN 251 PRECEDING AND CURRENT ROW
                ) AS max_252,
                MIN(close) OVER (
                    PARTITION BY stock_id ORDER BY date
                    ROWS BETWEEN 251 PRECEDING AND CURRENT ROW
                ) AS min_252
            FROM daily_prices
            WHERE date >= :history_cutoff AND close > 0
        )
        SELECT date,
            SUM(CASE WHEN close >= max_252 THEN 1 ELSE 0 END) AS new_high,
            SUM(CASE WHEN close <= min_252 THEN 1 ELSE 0 END) AS new_low
        FROM windowed
        WHERE date >= :cutoff
        GROUP BY date
        ORDER BY date
    """)
    rows = db.execute(sql, {"history_cutoff": history_cutoff, "cutoff": cutoff}).fetchall()

    result = [
        {
            "date": r.date if isinstance(r.date, str) else str(r.date),
            "new_high": int(r.new_high or 0),
            "new_low": int(r.new_low or 0),
        }
        for r in rows
    ]
    _bd_cache[cache_key] = {"data": result, "ts": now}
    return result


# ── Net Foreign Flow (aggregate market-level) ──────────────────────────────
@router.get("/foreign-flow")
def get_market_foreign_flow(
    days: int = Query(default=90, ge=7, le=365),
    db: Session = Depends(get_db),
):
    """Aggregate net foreign flow in IDR across all IDX stocks per day.
    Computes SUM(net_foreign_shares × close_price) by joining with daily_prices.
    """
    cutoff = date.today() - timedelta(days=days)
    # JOIN with daily_prices to get close_price, then compute IDR value per stock per day
    rows = (
        db.query(
            ForeignFlow.date,
            func.sum(ForeignFlow.foreign_buy * DailyPrice.close).label("buy_idr"),
            func.sum(ForeignFlow.foreign_sell * DailyPrice.close).label("sell_idr"),
            func.sum(ForeignFlow.net_foreign * DailyPrice.close).label("net_idr"),
        )
        .join(DailyPrice, (DailyPrice.stock_id == ForeignFlow.stock_id) & (DailyPrice.date == ForeignFlow.date))
        .filter(ForeignFlow.date >= cutoff)
        .group_by(ForeignFlow.date)
        .order_by(ForeignFlow.date)
        .all()
    )
    return [
        {
            "date": r.date.isoformat() if hasattr(r.date, "isoformat") else str(r.date),
            "foreign_buy": float(r.buy_idr or 0),
            "foreign_sell": float(r.sell_idr or 0),
            "net_foreign": float(r.net_idr or 0),
        }
        for r in rows
    ]


# ── AI Market News ──────────────────────────────────────────────────────────
_news_cache: dict = {}
_NEWS_CACHE_TTL = 6 * 3600  # 6 hours


@router.get("/news")
def get_market_news(
    news_date: Optional[str] = Query(None, description="YYYY-MM-DD, defaults to today"),
    db: Session = Depends(get_db),
):
    """Return pre-generated AI market brief from DB; live-generate if not found."""
    if news_date:
        target_date = date.fromisoformat(news_date)
    else:
        # Default to latest available brief in DB, fallback to yesterday
        latest = db.query(func.max(MarketNews.news_date)).scalar()
        target_date = latest if latest else (date.today() - timedelta(days=1))

    # 1. Check DB
    row = db.query(MarketNews).filter(MarketNews.news_date == target_date).first()
    if row and row.summary:
        return {
            "news_date": row.news_date.isoformat(),
            "summary": row.summary,
            "sentiment": row.sentiment,
            "sources": row.sources or [],
            "model": row.model,
            "generated_at": row.generated_at.isoformat() if row.generated_at else None,
            "cached": True,
        }

    # 2. In-memory cache (avoid re-generating within same TTL window)
    cache_key = target_date.isoformat()
    cached = _news_cache.get(cache_key)
    if cached and time.time() - cached["ts"] < _NEWS_CACHE_TTL:
        return cached["data"]

    # 3. Live generation
    from app.services.market_news_service import generate_market_news
    result = generate_market_news(db, target_date)
    if result is None:
        return {
            "news_date": target_date.isoformat(),
            "summary": None,
            "sentiment": None,
            "sources": [],
            "model": None,
            "generated_at": None,
            "cached": False,
        }

    data = {**result, "cached": False}
    _news_cache[cache_key] = {"data": data, "ts": time.time()}
    return data
