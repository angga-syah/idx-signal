"""Accumulation Scanner API endpoints."""
import math
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func, distinct, and_

from app.api.deps import get_db
from app.models.accumulation import AccumulationSignal, AccumulationTracking
from app.models.stock import Stock, Sector
from app.models.price import DailyPrice

router = APIRouter(prefix="/scanner", tags=["scanner"])


def _signal_to_dict(s: AccumulationSignal) -> dict:
    stock = s.stock
    sector_name = stock.sector.name if stock.sector else ""
    return {
        "id": s.id,
        "stock_id": s.stock_id,
        "ticker": stock.ticker,
        "stock_name": stock.name,
        "sector_name": sector_name,
        "signal_date": s.signal_date.isoformat(),
        "total_score": s.total_score,
        "confidence": s.confidence,
        "ma_spread_pct": s.ma_spread_pct,
        "price_to_ma20_pct": s.price_to_ma20_pct,
        "above_all_ma": s.above_all_ma,
        "consecutive_days": s.consecutive_days,
        "is_fresh": s.is_fresh,
        "macd_bullish": s.macd_bullish,
        "stoch_bullish": s.stoch_bullish,
        "indicator_score": s.indicator_score,
        "volume_ratio": s.volume_ratio,
        "atr_pct": s.atr_pct,
        "volume_divergence": s.volume_divergence,
        "entry_price": s.entry_price,
        "stop_loss": s.stop_loss,
        "target_1": s.target_1,
        "also_eod": s.also_eod,
        "also_live": s.also_live,
        # Stockbit smart money data (may be None if not yet fetched)
        "stockbit_score": getattr(s, "stockbit_score", None),
        "bandar_accdist": getattr(s, "bandar_accdist", None),
    }


@router.get("")
def list_scanner_signals(
    date: Optional[str] = Query(None),
    min_score: float = Query(35),
    confidence: Optional[str] = Query(None),
    above_all_ma: Optional[bool] = Query(None),
    fresh_only: Optional[bool] = Query(None),
    sort_by: str = Query("total_score"),
    sort_dir: str = Query("desc"),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """List accumulation signals for a date."""
    query = (
        db.query(AccumulationSignal)
        .join(Stock)
        .options(joinedload(AccumulationSignal.stock).joinedload(Stock.sector))
    )

    # Date filter: use provided date or latest available
    if date:
        query = query.filter(AccumulationSignal.signal_date == date)
    else:
        latest_date = db.query(func.max(AccumulationSignal.signal_date)).scalar()
        if not latest_date:
            return {"items": [], "total": 0, "page": 1, "per_page": per_page, "pages": 0, "signal_date": None}
        query = query.filter(AccumulationSignal.signal_date == latest_date)

    # Filters
    query = query.filter(AccumulationSignal.total_score >= min_score)
    if confidence:
        query = query.filter(AccumulationSignal.confidence == confidence)
    if above_all_ma:
        query = query.filter(AccumulationSignal.above_all_ma == True)
    if fresh_only:
        query = query.filter(AccumulationSignal.is_fresh == True)

    # Sort — whitelist valid columns to prevent AttributeError with arbitrary input
    _VALID_SORT = {
        "total_score", "signal_date", "consecutive_days", "ma_spread_pct",
        "price_to_ma20_pct", "atr_pct", "volume_ratio", "indicator_score",
    }
    if sort_by not in _VALID_SORT:
        sort_by = "total_score"
    sort_col = getattr(AccumulationSignal, sort_by)
    if sort_dir == "asc":
        query = query.order_by(sort_col.asc())
    else:
        query = query.order_by(sort_col.desc())

    # Paginate
    total = query.count()
    pages = math.ceil(total / per_page) if per_page else 1
    items = query.offset((page - 1) * per_page).limit(per_page).all()

    # Get the actual date for display
    signal_date = items[0].signal_date.isoformat() if items else (date or None)

    return {
        "items": [_signal_to_dict(s) for s in items],
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": pages,
        "signal_date": signal_date,
    }


@router.get("/history/{ticker}")
def get_ticker_accumulation_history(
    ticker: str,
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """All accumulation signals for a specific ticker, newest first."""
    stock = db.query(Stock).filter(Stock.ticker == ticker.upper()).first()
    if not stock:
        return []

    query = (
        db.query(AccumulationSignal)
        .filter(AccumulationSignal.stock_id == stock.id)
        .options(joinedload(AccumulationSignal.stock).joinedload(Stock.sector))
        .order_by(AccumulationSignal.signal_date.desc())
    )
    if start_date:
        query = query.filter(AccumulationSignal.signal_date >= start_date)
    if end_date:
        query = query.filter(AccumulationSignal.signal_date <= end_date)

    signals = query.limit(200).all()
    return [_signal_to_dict(s) for s in signals]


@router.get("/markers/{ticker}")
def get_ticker_accumulation_markers(
    ticker: str,
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """Accumulation signal markers for the chart (same format as buy signal markers)."""
    stock = db.query(Stock).filter(Stock.ticker == ticker.upper()).first()
    if not stock:
        return []

    query = db.query(AccumulationSignal).filter(AccumulationSignal.stock_id == stock.id)
    if start_date:
        query = query.filter(AccumulationSignal.signal_date >= start_date)
    if end_date:
        query = query.filter(AccumulationSignal.signal_date <= end_date)

    signals = query.order_by(AccumulationSignal.signal_date.asc()).all()

    markers = []
    for s in signals:
        conf = s.confidence
        color = "#a855f7" if conf == "strong" else "#7c3aed" if conf == "moderate" else "#6b21a8"
        label = f"ACC {s.total_score}"
        if s.consecutive_days >= 20:
            label += f" {s.consecutive_days}d"
        markers.append({
            "time": s.signal_date.isoformat(),
            "position": "aboveBar",
            "color": color,
            "shape": "circle",
            "text": label,
            "score": s.total_score,
        })
    return markers


@router.get("/dates")
def get_scanner_dates(db: Session = Depends(get_db)):
    """Get all dates that have accumulation scan results."""
    dates = (
        db.query(distinct(AccumulationSignal.signal_date))
        .order_by(AccumulationSignal.signal_date.desc())
        .all()
    )
    return [d[0].isoformat() for d in dates]


@router.get("/history")
def get_accumulation_history(
    ticker: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """Get past accumulation signals with breakout tracking.
    Shows if stocks that appeared in accumulation later had EOD buy signals.
    """
    from app.models.signal import BuySignal

    query = (
        db.query(AccumulationSignal)
        .join(Stock, Stock.id == AccumulationSignal.stock_id)
        .options(joinedload(AccumulationSignal.stock).joinedload(Stock.sector))
    )

    if ticker:
        query = query.filter(Stock.ticker == ticker.upper())
    if start_date:
        query = query.filter(AccumulationSignal.signal_date >= start_date)
    if end_date:
        query = query.filter(AccumulationSignal.signal_date <= end_date)
    else:
        # Default: last 60 days
        cutoff = date.today() - timedelta(days=60)
        query = query.filter(AccumulationSignal.signal_date >= cutoff)

    total = query.count()
    items = query.order_by(AccumulationSignal.signal_date.desc(), AccumulationSignal.total_score.desc()).offset((page - 1) * per_page).limit(per_page).all()

    # Batch-load buy signals for the same tickers to check breakout
    stock_ids = list({s.stock_id for s in items})
    buy_signal_rows = (
        db.query(BuySignal.stock_id, BuySignal.signal_date, BuySignal.total_score)
        .filter(BuySignal.stock_id.in_(stock_ids))
        .all()
    )
    # Map: stock_id -> list of buy signal dates
    buy_dates: dict[int, list] = {}
    for bs in buy_signal_rows:
        buy_dates.setdefault(bs.stock_id, []).append(bs.signal_date)

    result = []
    for s in items:
        # Find nearest buy signal AFTER accumulation signal (within 30 days)
        later_buys = [
            d for d in buy_dates.get(s.stock_id, [])
            if s.signal_date < d <= s.signal_date + timedelta(days=30)
        ]
        breakout_date = min(later_buys).isoformat() if later_buys else None
        days_to_breakout = (min(later_buys) - s.signal_date).days if later_buys else None

        result.append({
            "id": s.id,
            "ticker": s.stock.ticker,
            "stock_name": s.stock.name,
            "sector_name": s.stock.sector.name if s.stock.sector else "",
            "signal_date": s.signal_date.isoformat(),
            "total_score": s.total_score,
            "confidence": s.confidence,
            "ma_spread_pct": s.ma_spread_pct,
            "consecutive_days": s.consecutive_days,
            "is_fresh": s.is_fresh,
            "also_eod": s.also_eod,
            "breakout_date": breakout_date,
            "days_to_breakout": days_to_breakout,
            "broke_out": breakout_date is not None,
        })

    pages = math.ceil(total / per_page) if total > 0 else 1
    return {"items": result, "total": total, "page": page, "per_page": per_page, "pages": pages}


@router.get("/performance")
def scanner_performance(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    confidence: Optional[str] = Query("strong"),
    db: Session = Depends(get_db),
):
    """Performance summary for accumulation signals — reads from AccumulationTracking table."""
    sig_query = db.query(AccumulationSignal).options(joinedload(AccumulationSignal.stock))
    if start_date:
        sig_query = sig_query.filter(AccumulationSignal.signal_date >= start_date)
    if end_date:
        sig_query = sig_query.filter(AccumulationSignal.signal_date <= end_date)
    if confidence:
        sig_query = sig_query.filter(AccumulationSignal.confidence == confidence)

    signals = sig_query.all()
    if not signals:
        return {"total_signals": 0, "completed_signals": 0, "overall_win_rate": 0,
                "avg_return_pct": 0, "ref_day": None, "by_day": [], "signals": []}

    signal_ids = [s.id for s in signals]
    sig_map = {s.id: s for s in signals}

    # Load all filled tracking rows for these signals
    tracking_rows = (
        db.query(AccumulationTracking)
        .filter(
            AccumulationTracking.signal_id.in_(signal_ids),
            AccumulationTracking.is_filled == True,
            AccumulationTracking.price_change_pct.isnot(None),
        )
        .all()
    )

    # Group by tracking_day for by_day stats
    tracking_days = [5, 10, 20, 30, 40, 50, 60, 70, 80, 90]
    by_day_stats = {d: {"returns": [], "wins": 0} for d in tracking_days}
    # Group by signal_id for per-signal rows
    sig_tracking: dict = {}
    for t in tracking_rows:
        if t.tracking_day in by_day_stats:
            by_day_stats[t.tracking_day]["returns"].append(t.price_change_pct)
            if t.price_change_pct > 0:
                by_day_stats[t.tracking_day]["wins"] += 1
        sig_tracking.setdefault(t.signal_id, {})[t.tracking_day] = t

    # Build per-signal rows
    signal_rows = []
    for sig in signals:
        row = {
            "ticker": sig.stock.ticker,
            "name": sig.stock.name,
            "signal_date": sig.signal_date.isoformat(),
            "score": sig.total_score,
            "confidence": sig.confidence,
            "entry_price": sig.entry_price,
            "ma_spread_pct": sig.ma_spread_pct,
            "consecutive_days": sig.consecutive_days,
        }
        for td in tracking_days:
            t = sig_tracking.get(sig.id, {}).get(td)
            row[f"d{td}_close"] = t.close_price if t else None
            row[f"d{td}_return"] = t.price_change_pct if t else None
        signal_rows.append(row)

    # Build by_day summary cards
    by_day = []
    for td in tracking_days:
        rets = by_day_stats[td]["returns"]
        if rets:
            by_day.append({
                "day": td,
                "tracked": len(rets),
                "win_rate": round(by_day_stats[td]["wins"] / len(rets) * 100, 1),
                "avg_return": round(sum(rets) / len(rets), 2),
                "best": round(max(rets), 1),
                "worst": round(min(rets), 1),
            })

    # Overall stats from best (longest filled) day
    ref_day, overall_wr, overall_avg, completed = None, 0, 0, 0
    for td in [90, 80, 70, 60, 50, 40, 30, 20, 10, 5]:
        rets = by_day_stats[td]["returns"]
        if rets:
            ref_day = td
            overall_wr = round(by_day_stats[td]["wins"] / len(rets) * 100, 1)
            overall_avg = round(sum(rets) / len(rets), 2)
            completed = len(rets)
            break

    return {
        "total_signals": len(signals),
        "completed_signals": completed,
        "overall_win_rate": overall_wr,
        "avg_return_pct": overall_avg,
        "ref_day": ref_day,
        "by_day": by_day,
        "signals": signal_rows,
    }


@router.post("/run-prepump")
def run_prepump_scan(
    signal_date: Optional[date] = None,
    db: Session = Depends(get_db),
):
    """Manually trigger pre-pump signal scan for a specific date."""
    from app.services.prepump_engine import generate_prepump_signals
    from datetime import date as date_type
    target = signal_date or (date_type.today() - timedelta(days=1))
    count, errors = generate_prepump_signals(db, signal_date=target)
    return {
        "status": "done",
        "date": target,
        "signals_generated": count,
        "errors": errors,
    }


@router.post("/run-stockbit-fetch")
def run_stockbit_fetch(
    target_date: Optional[date] = None,
    db: Session = Depends(get_db),
):
    """Manually trigger Stockbit broker data fetch for signal stocks."""
    from app.services.stockbit_fetcher import fetch_and_store_broker_data
    from datetime import date as date_type
    td = target_date or (date_type.today() - timedelta(days=1))
    stored, tickers_stored, errors = fetch_and_store_broker_data(db, target_date=td)
    return {
        "status": "done",
        "date": td,
        "rows_stored": stored,
        "tickers_stored": tickers_stored,
        "errors": errors[:20],   # cap to avoid huge response
    }
